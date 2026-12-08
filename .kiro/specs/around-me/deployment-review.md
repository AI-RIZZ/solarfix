# Around me deployment review

These are proposed infrastructure and prompt changes for approval. This file is a review artifact.

## DynamoDB and secret proposal

```yaml
AroundMeEvents:
  Type: AWS::DynamoDB::Table
  Properties:
    TableName: !Sub '${AWS::StackName}-area-events'
    BillingMode: PAY_PER_REQUEST
    AttributeDefinitions:
      - AttributeName: pk
        AttributeType: S
      - AttributeName: sk
        AttributeType: S
    KeySchema:
      - AttributeName: pk
        KeyType: HASH
      - AttributeName: sk
        KeyType: RANGE
    TimeToLiveSpecification:
      AttributeName: ttl
      Enabled: true

AroundMeKey:
  Type: AWS::SecretsManager::Secret
  Properties:
    Name: !Sub '${AWS::StackName}/area-key'
    GenerateSecretString:
      PasswordLength: 48
      ExcludePunctuation: true
```

Let Secrets Manager generate the value in `ap-southeast-5`. Resolve it as `SOLARFIX_AREA_KEY` for the diagnosis and area Lambdas using the same CloudFormation dynamic-reference pattern used for `CounterKey`.

```yaml
SOLARFIX_AREA_KEY: !Sub '{{resolve:secretsmanager:${AroundMeKey}:SecretString:::}}'
```

Keep the secret out of source, CI variables and stack outputs. The CloudFormation execution identity requires `GetSecretValue` for this one secret to resolve the dynamic reference. Neither Lambda needs a runtime Secrets Manager permission. If the root is rotated, update both functions together so both use the same value. Plan the transition before rotation because changing the key affects repeat counting and grants in flight. [CloudFormation Secrets Manager dynamic references](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/dynamic-references-secretsmanager.html)

## New IAM permissions

Draft inline policy for the new Area Lambda role. Substitute `AWS_ACCOUNT_ID`, deployed `PRIMARY_MODEL` and its matching `PRIMARY_MODEL_ID` without `global.`. The current primary is `global.anthropic.claude-haiku-4-5-20251001-v1:0`. The existing diagnosis role gets no new policy actions.

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "AreaEvents",
      "Effect": "Allow",
      "Action": ["dynamodb:Query", "dynamodb:PutItem"],
      "Resource": "arn:aws:dynamodb:ap-southeast-5:AWS_ACCOUNT_ID:table/SolarFixPreview-area-events"
    },
    {
      "Sid": "AreaLogs",
      "Effect": "Allow",
      "Action": ["logs:CreateLogStream", "logs:PutLogEvents"],
      "Resource": "arn:aws:logs:ap-southeast-5:AWS_ACCOUNT_ID:log-group:/aws/lambda/SolarFixPreview-area:log-stream:*"
    },
    {
      "Sid": "AreaNeighbourContextModel",
      "Effect": "Allow",
      "Action": "bedrock:InvokeModel",
      "Resource": "arn:aws:bedrock:ap-southeast-5:AWS_ACCOUNT_ID:inference-profile/PRIMARY_MODEL"
    },
    {
      "Sid": "AreaNeighbourContextModelDestinations",
      "Effect": "Allow",
      "Action": "bedrock:InvokeModel",
      "Resource": [
        "arn:aws:bedrock:ap-southeast-5::foundation-model/PRIMARY_MODEL_ID",
        "arn:aws:bedrock:::foundation-model/PRIMARY_MODEL_ID"
      ],
      "Condition": {
        "ArnEquals": {
          "bedrock:InferenceProfileArn": "arn:aws:bedrock:ap-southeast-5:AWS_ACCOUNT_ID:inference-profile/PRIMARY_MODEL"
        }
      }
    }
  ]
}
```

- Trust `lambda.amazonaws.com` with `sts:AssumeRole` for `SolarFixPreview-AreaLambdaRole`. The Area Lambda permissions cover one table, one log group and the existing primary inference profile. Case-table access and a refusal-model grant are unnecessary.
- Resource-based `lambda:InvokeFunction` for `apigateway.amazonaws.com` on `${AWS::StackName}-area`, with one source ARN per route. Use `arn:aws:execute-api:ap-southeast-5:AWS_ACCOUNT_ID:AREA_API_ID/area/GET/area`, `/area/POST/area/report`, and `/area/POST/longhouse-code`. Pin the source to the new API, stage, verb and path. Show the translated SAM permissions before deployment, as SAM can generate a stage wildcard if left to its implicit route grants.

| Deployment identity grant | Proposed scope |
| --- | --- |
| Existing `ManageSolarFixLambdaRole` and `PassSolarFixRoleToLambda` action sets | Add the exact `SolarFixPreview-AreaLambdaRole` ARN. Keep the `iam:PassedToService = lambda.amazonaws.com` condition. |
| Existing `ManageSolarFixLambda`, `ManageSolarFixHistory`, `ManageSolarFixLogs`, and `ManageSolarFixSecrets` action sets | Add the exact `SolarFixPreview-area` function, `SolarFixPreview-area-events` table, `/aws/lambda/SolarFixPreview-area` log group and `/area-key-??????` secret ARNs for the same account. The existing region-constrained `secretsmanager:GetRandomPassword` grant covers key generation. No change to the GitHub OIDC trust relationship. |
| CloudFront cache policy | Proposed `cloudfront:CreateCachePolicy` on `*` as required by the API, and `cloudfront:GetCachePolicy`, `cloudfront:UpdateCachePolicy`, `cloudfront:DeleteCachePolicy` on `arn:aws:cloudfront::AWS_ACCOUNT_ID:cache-policy/*`. If the provider uses `cloudfront:GetCachePolicyConfig`, the AWS authorization reference does not list a resource-level scope for that read. Narrow the scoped actions to the created policy ID after creation where possible. The new cache policy forwards `lh`, `cell`, and `district` only. [CloudFront service authorization](https://docs.aws.amazon.com/service-authorization/latest/reference/list_cloudfront.html) |
| CloudFront WAF | A separately authorized admin creates the named scope-`CLOUDFRONT` ACL in the global control plane (`us-east-1`). It has one IP rate rule with an exact path scope for the three routes and a default allow action. Logging stays disabled. Pass its ARN to the Malaysia stack and associate it using the existing, distribution-scoped `cloudfront:UpdateDistribution` action. If the deployment account requires a WAF read, propose `wafv2:GetWebACL` only on that ARN. WAF write permissions stay with the edge administrator. [CloudFormation CloudFront association](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-wafv2-webaclassociation.html) · [WAF rate rule settings](https://docs.aws.amazon.com/waf/latest/developerguide/waf-rule-statement-type-rate-based-high-level-settings.html) |
| New API and usage plan configuration | The existing regional `apigateway:GET/POST/PUT/PATCH/DELETE` deployment statements cover management of REST APIs, API keys and usage plans in this account. Reuse the same CloudFront origin key in a separate plan. |

## Proposed prompt diff

The v2 assessment prompt receives one additional output field and no area data. The field is optional for older recorded replies. The Area Lambda owns the separate explanation prompt. Its validation permits a single sentence, with the existing safety and privacy screening, and no other result fields.

```diff
--- v2 ASSESSMENT_INSTRUCTIONS (current)
+++ v2 ASSESSMENT_INSTRUCTIONS (proposed addition)
+Set power_pattern to night_cutoff for a reported cut-off after dark,
+no_power for explicitly reported total loss of power, or other.
+Use only what the resident reports about the power pattern.
+Keep the existing outcome and reason definitions and safety rules.

--- Area follow-up (new)
+++ Area follow-up (proposed)
+You receive one anonymized sentence counting reports from other devices
+in the same area and category over the last 24 hours. The assessment
+is already complete. Write one kind, plain sentence in the requested language.
+Several similar reports may suggest a shared cause, such as the weather
+or shared solar equipment. Say that this is possible and unconfirmed.
+If the resident independently says only their own home is affected, a
+local cause is also possible. Never infer isolation from the counts.
+Never change the diagnosis, downplay danger, identify a person or area,
+or give any instructions for handling solar equipment. Output only
+the extra explanation sentence under explanation_addendum.
```

Example model input, generated by the server only after confirming three other device hashes in the matched category.

> 3 other homes in this longhouse reported night cut-offs in the last 24 hours.

The extra call receives this sentence, the output language and, where relevant, a structured scope enum. It receives none of the resident's words or area identifiers. No call below threshold, on danger, or on an invalid/late response.

## Incremental cost at 100 reports per day

30-day planning estimate in USD before tax and free-tier credits. Assumes 3,000 reports, up to three writes per opted-in report, 3,000 aggregate loads, 3,000 report follow-ups and up to 1,000 code lookups. Existing diagnosis and photo inference are outside this feature estimate.

| Item | Scenario | Approx. monthly cost |
| --- | --- | ---: |
| DynamoDB | 9,000 write units at $0.64/M, 150,000 assumed read units at $0.1285/M, about 1 MB of active reported events | $0.03 |
| REST API, Lambda, modest edge requests and logs | About 7,000 extra invocations before cache hits. Malaysia REST API rate $3.825/M for the first tier. Includes an allowance for subsecond Lambda runtime and small responses. | $0.05–$0.15 |
| Secrets Manager | One extra root key | $0.40 |
| AWS WAF | One pay-as-you-go ACL and one rate rule, with up to 100,000 viewer requests across the distribution | $6.06 |
| Optional Bedrock context | Zero to 3,000 qualifying reports at about 200 input and 80 output tokens each, using global Haiku 4.5 at $1/M and $5/M tokens | $0–$1.80 |
| **Total** | **At the above volumes and current list rates** | **$6.54–$8.44** |

Actual cache hit rate, rollups read, opted-in reports, code lookups and token usage vary. The AWS WAF charge is the main fixed cost and may change before deployment. Prices checked December 8, 2026. [Malaysia DynamoDB price list](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonDynamoDB/current/ap-southeast-5/index.json) · [Malaysia API Gateway price list](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonApiGateway/current/ap-southeast-5/index.json) · [AWS Lambda pricing](https://aws.amazon.com/lambda/pricing/) · [AWS Secrets Manager pricing](https://aws.amazon.com/secrets-manager/pricing/) · [AWS WAF pricing](https://aws.amazon.com/waf/pricing/) · [Anthropic's Bedrock list prices](https://assets.claude.com/5633dc848caa431115468f31c7085d695bbfb9cc.pdf#page=8)
