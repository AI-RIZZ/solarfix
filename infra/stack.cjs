const { isIPv4 } = require('node:net');
const path = require('node:path');
const cdk = require('aws-cdk-lib');
const apigateway = require('aws-cdk-lib/aws-apigateway');
const cloudfront = require('aws-cdk-lib/aws-cloudfront');
const dynamodb = require('aws-cdk-lib/aws-dynamodb');
const iam = require('aws-cdk-lib/aws-iam');
const lambda = require('aws-cdk-lib/aws-lambda');
const logs = require('aws-cdk-lib/aws-logs');
const origins = require('aws-cdk-lib/aws-cloudfront-origins');
const s3 = require('aws-cdk-lib/aws-s3');
const s3deploy = require('aws-cdk-lib/aws-s3-deployment');
const secrets = require('aws-cdk-lib/aws-secretsmanager');

const primary = process.env.SOLARFIX_PRIMARY_MODEL;
const refusal = process.env.SOLARFIX_REFUSAL_MODEL;
const previewIp = process.env.SOLARFIX_PREVIEW_IPV4;
const pairs = new Map([
  ['global.anthropic.claude-haiku-5-5', 'global.anthropic.claude-sonnet-5-5'],
  ['global.anthropic.claude-haiku-4-5-20251001-v1:0', 'global.anthropic.claude-sonnet-4-6'],
]);
if (!pairs.has(primary) || pairs.get(primary) !== refusal) {
  throw new Error('Set SOLARFIX_PRIMARY_MODEL and SOLARFIX_REFUSAL_MODEL to a documented Claude profile pair.');
}
if (!isIPv4(previewIp ?? '')) {
  throw new Error('Set SOLARFIX_PREVIEW_IPV4 to the public IPv4 address allowed to access the cloud preview.');
}

const app = new cdk.App();
const stack = new cdk.Stack(app, 'SolarFixPreview', {
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    region: process.env.AWS_REGION ?? 'ap-southeast-5',
  },
});

const table = new dynamodb.Table(stack, 'Cases', {
  partitionKey: { name: 'pk', type: dynamodb.AttributeType.STRING },
  billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
  timeToLiveAttribute: 'expires_at',
  removalPolicy: cdk.RemovalPolicy.RETAIN,
});
const counterKey = new secrets.Secret(stack, 'CounterKey', {
  generateSecretString: { passwordLength: 48, excludePunctuation: true },
});
const handler = new lambda.Function(stack, 'Handler', {
  runtime: lambda.Runtime.PYTHON_3_12,
  handler: 'solarfix.lambda_handler.handler',
  code: lambda.Code.fromAsset(path.join(__dirname, '.build/lambda')),
  memorySize: 512,
  timeout: cdk.Duration.seconds(27),
  reservedConcurrentExecutions: 2,
  logGroup: new logs.LogGroup(stack, 'HandlerLogs', { retention: logs.RetentionDays.ONE_WEEK }),
  environment: {
    SOLARFIX_CASE_TABLE: table.tableName,
    SOLARFIX_COUNTER_KEY: counterKey.secretValue.unsafeUnwrap(),
    SOLARFIX_PRIMARY_MODEL: primary,
    SOLARFIX_REFUSAL_MODEL: refusal,
  },
});
table.grant(handler, 'dynamodb:GetItem', 'dynamodb:PutItem', 'dynamodb:UpdateItem');

for (const profile of [primary, refusal]) {
  const model = profile.slice('global.'.length);
  const profileArn = stack.formatArn({ service: 'bedrock', resource: 'inference-profile', resourceName: profile });
  handler.addToRolePolicy(new iam.PolicyStatement({ actions: ['bedrock:InvokeModel'], resources: [profileArn] }));
  handler.addToRolePolicy(new iam.PolicyStatement({
    actions: ['bedrock:InvokeModel'],
    resources: [stack.region, ''].map(region => stack.formatArn({
      service: 'bedrock', region, account: '', resource: 'foundation-model', resourceName: model,
    })),
    conditions: { ArnEquals: { 'bedrock:InferenceProfileArn': profileArn } },
  }));
}

const api = new apigateway.RestApi(stack, 'Api', {
  endpointTypes: [apigateway.EndpointType.REGIONAL],
  cloudWatchRole: false,
  deployOptions: { stageName: 'preview', throttlingRateLimit: 2, throttlingBurstLimit: 2 },
});
const integration = new apigateway.LambdaIntegration(handler, { timeout: cdk.Duration.seconds(29), allowTestInvoke: false });
for (const route of ['diagnose', 'chat']) {
  api.root.addResource(route).addMethod('POST', integration, { apiKeyRequired: true });
}
const originKey = new secrets.Secret(stack, 'ApiOriginKey', {
  generateSecretString: { passwordLength: 48, excludePunctuation: true },
});
const secretValue = originKey.secretValue.unsafeUnwrap();
const apiKey = api.addApiKey('CloudFrontApiKey', { value: secretValue });
const usagePlan = api.addUsagePlan('PreviewUsage', {
  apiStages: [{ api, stage: api.deploymentStage }],
  throttle: { rateLimit: 2, burstLimit: 2 },
  quota: { limit: 100, period: apigateway.Period.DAY },
});
usagePlan.addApiKey(apiKey);

const site = new s3.Bucket(stack, 'Site', {
  blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
  encryption: s3.BucketEncryption.S3_MANAGED,
  enforceSSL: true,
});
const previewAccess = new cloudfront.Function(stack, 'PreviewAccess', {
  runtime: cloudfront.FunctionRuntime.JS_2_0,
  code: cloudfront.FunctionCode.fromInline(`function handler(event) {
    if (event.viewer.ip === ${JSON.stringify(previewIp)}) return event.request;
    return {statusCode: 403, statusDescription: 'Forbidden', headers: {'cache-control': {value: 'no-store'}}};
  }`),
});
const headers = new cloudfront.ResponseHeadersPolicy(stack, 'SecurityHeaders', {
  securityHeadersBehavior: {
    contentTypeOptions: { override: true },
    referrerPolicy: { referrerPolicy: cloudfront.HeadersReferrerPolicy.NO_REFERRER, override: true },
    contentSecurityPolicy: {
      contentSecurityPolicy: "default-src 'self'; img-src 'self' blob: data:; object-src 'none'; frame-ancestors 'none'",
      override: true,
    },
  },
});
const commonBehavior = {
  viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.HTTPS_ONLY,
  responseHeadersPolicy: headers,
  functionAssociations: [{ function: previewAccess, eventType: cloudfront.FunctionEventType.VIEWER_REQUEST }],
};
const apiBehavior = {
  ...commonBehavior,
  origin: new origins.HttpOrigin(cdk.Fn.select(2, cdk.Fn.split('/', api.url)), {
    originPath: `/${api.deploymentStage.stageName}`,
    protocolPolicy: cloudfront.OriginProtocolPolicy.HTTPS_ONLY,
    customHeaders: { 'X-Api-Key': secretValue },
  }),
  allowedMethods: cloudfront.AllowedMethods.ALLOW_ALL,
  cachePolicy: cloudfront.CachePolicy.CACHING_DISABLED,
  originRequestPolicy: new cloudfront.OriginRequestPolicy(stack, 'ApiRequestHeaders', {
    headerBehavior: cloudfront.OriginRequestHeaderBehavior.allowList('Content-Type'),
  }),
};
const distribution = new cloudfront.Distribution(stack, 'Distribution', {
  defaultRootObject: 'index.html',
  defaultBehavior: { ...commonBehavior, origin: origins.S3BucketOrigin.withOriginAccessControl(site) },
  additionalBehaviors: { '/diagnose': apiBehavior, '/chat': apiBehavior },
  enableIpv6: false,
});
new s3deploy.BucketDeployment(stack, 'WebAssets', {
  sources: [s3deploy.Source.asset(path.join(__dirname, '../web/dist'))],
  destinationBucket: site,
  distribution,
  distributionPaths: ['/*'],
});
new cdk.CfnOutput(stack, 'PreviewUrl', { value: `https://${distribution.distributionDomainName}` });
