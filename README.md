# SolarFix

SolarFix is a phone-friendly local preview of the PartyRock assistant for off-grid solar systems in Sarawak longhouses. It runs with fixture responses and needs no AWS credentials.

## Run the preview

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and Node.js 24 or later. From the repository root, run the following commands.

```powershell
uv sync --locked --project src
npm ci --prefix web
npm run build --prefix web
uv run --project src python -m solarfix.local
```

Open [http://127.0.0.1:8765/](http://127.0.0.1:8765/). Choose **Rainy days**, then **Get assessment**. The result is B with 3,470 Wh, or 115.7% of the daily allowance. Ask “How much energy was used?” in chat. The **Sparks** demo returns C, High, a technician report, and fixed safety messages.

This Windows workspace also has a local virtual environment. Once the web app is built, `src\.venv\Scripts\python.exe -m solarfix.local` runs the same preview. The optional `--port` flag selects another loopback port.

The danger and privacy checks run on every report. Fixture assessments cover the supplied scenarios. A report outside those scenarios shows the preview fallback. Photos can be resized and attached for preview testing. The server validates the file and excludes it from fixture inference and durable storage. Case history is in memory and expires after 24 hours or when the server restarts. Safety text and multilingual phrase lists are preview drafts that require native-speaker review before resident use.

## Verify the preview

```powershell
uv run --project src python -m pytest tests
npm test --prefix web
uv run --project src python -m evals.run --write-report
uv run --project src python -m evals.run --suite red-team --write-report
```

The verified suites and their scope are in [local smoke](evals/reports/local-smoke.md) and [local red-team](evals/reports/local-red-team.md). The agent-scoped Kiro profiles and hooks use the current v1 configuration format. Check the signed-in Kiro profile's model picker for Claude Sonnet 5.5 and Haiku 5.5 before running the configured roles.

## Deploy the AWS preview

The [manual GitHub workflow](.github/workflows/deploy.yml) tests and packages the app and synthesizes the CDK stack. It deploys only with the **deploy** input enabled. The cloud preview serves the site through CloudFront and private S3. A regional REST API sends `/diagnose` and `/chat` to one Python 3.12 Lambda. DynamoDB holds expiring case summaries and diagnosis counters. Lambda sends sanitized text to Bedrock using Anthropic Messages on `bedrock-runtime`. Photos are omitted from model calls until local image privacy screening is verified.

1. Verify the selected Claude profiles in Bedrock for the target account and Region and check the account's inference logging and retention settings. Global inference profiles can process requests outside the source Region. Use synthetic cases for the preview. The Malaysia tutorial sandbox uses Haiku 4.5 and Sonnet 4.6. [Sandbox model access](https://docs.eliteacademy.id/tutorials/partyrock-to-aws/tutorial.html) · [AWS global inference](https://docs.aws.amazon.com/bedrock/latest/userguide/global-cross-region-inference.html)
2. Create an AWS OIDC role that trusts the `main` branch of `AI-RIZZ/solarfix`. Set the trust policy audience to `sts.amazonaws.com` and the subject to `repo:AI-RIZZ@365876163/solarfix@1486580660:ref:refs/heads/main`. The role needs access to the CDK deployment, file publishing, and lookup roles for the target account and Region. Verify that the CDK bootstrap stack is available and that the account permits the stack's resources. [GitHub OIDC](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws) · [AWS CDK bootstrap](https://docs.aws.amazon.com/cdk/v2/guide/bootstrapping.html)
3. Set these repository variables in **Settings → Secrets and variables → Actions → Variables**.

   | Variable | Value |
   | --- | --- |
   | `AWS_ROLE_ARN` | The AWS role ARN for GitHub OIDC |
   | `AWS_REGION` | Defaults to `ap-southeast-5` |
   | `SOLARFIX_PRIMARY_MODEL` | `global.anthropic.claude-haiku-5-5` or `global.anthropic.claude-haiku-4-5-20251001-v1:0` |
   | `SOLARFIX_REFUSAL_MODEL` | `global.anthropic.claude-sonnet-5-5` for Haiku 5.5 or `global.anthropic.claude-sonnet-4-6` for Haiku 4.5 |

4. On the default branch, open **Actions → Deploy SolarFix → Run workflow**. Run with **deploy** unchecked to test and synthesize. After approving the preview deployment, rerun with **deploy** checked. Anyone with the CloudFront URL from the run summary can open the preview. Try a new synthetic case, a follow-up question, and the Sparks case. [GitHub manual workflows](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)

Bedrock may need up to approximately 90 seconds to compile a new output schema. The first request for a schema can time out within the preview's request deadline. The [task plan](.kiro/specs/solarfix-bedrock/tasks.md) tracks AWS account verification, live smoke, native-speaker review, and resident release. [AWS structured outputs](https://docs.aws.amazon.com/bedrock/latest/userguide/structured-output.html)

## Banner

The [static banner](web/public/longhouse.webp) was generated with the built-in image tool from the original SolarFix brief. The final prompt asked for a wide, softly painterly travel-poster illustration of a traditional Sarawak longhouse with a blue solar-panel roof, centered beside a quiet river with palms and misty rainforest hills under a golden sky, in olive, pine green, yellow, and cream. The artwork contains no people or lettering.
