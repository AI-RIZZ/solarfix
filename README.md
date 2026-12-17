# SolarFix

**Judges:** start with [README-for-judges.txt](README-for-judges.txt): where to find the live app, the checklist review, the report, the lab files and all evidence.

## What it does

SolarFix helps people in SARES solar longhouses and villages in Sarawak when their solar power goes wrong. It's a phone-friendly website, live at https://d2goi3b8ejbbxq.cloudfront.net, in English and Malay (Iban texts are waiting for a native speaker's review).

- **Report a problem:** the resident describes what happened, with up to 5 photos. SolarFix gives the likely cause, what to do now (including a keep-clear warning when there are danger signs), and a prepared report for the caretaker or Sarawak Energy.
- **Ask SolarFix:** follow-up questions about the assessment.
- **Energy planner:** "Can I use the fan for 5 hours?" against the home's daily allowance.
- **Around me:** a map of SARES villages and longhouses, with problems reported nearby.

Answers are written by AI and may be wrong, and the app says so on screen.

## How it's built

```mermaid
flowchart LR
  P["Resident's phone"] --> CF["CloudFront<br/>website and API address"]
  CF --> API["API Gateway<br/>throttling, 1,000 requests a day"]
  API --> L["Lambda<br/>SolarFix API (Python)"]
  L --> G["CendekiAwan AI gateway<br/>Claude Haiku 5.5"]
  L --> B["Amazon Bedrock with a Guardrail<br/>Claude Haiku 4.5, Sonnet 4.6"]
  L --> D[("DynamoDB<br/>cases, Around me reports")]
  L --> W["Weather<br/>MET Malaysia, Open-Meteo"]
```

The phone loads the website from CloudFront, which also passes API calls to API Gateway. API Gateway limits requests, then a Lambda function handles each report. It asks Claude through the CendekiAwan gateway first, and falls back to Amazon Bedrock if the gateway is slow or refuses. Every Bedrock call carries the SolarFix guardrail, and the resident's words are checked with it before a gateway call. The gateway's answer is checked with it too; if the guardrail stops it, Bedrock answers instead. Cases and Around me reports are kept in DynamoDB. Everything is defined in [infra/template.yaml](infra/template.yaml). The model choice is explained in [docs/model-choice.md](docs/model-choice.md).

Model: Claude Haiku 5.5 through the CendekiAwan gateway, with global.anthropic.claude-haiku-4-5-20251001-v1:0 on Amazon Bedrock as the fallback. Why: in our five Lab 2 tests Haiku answered faster on 4 of 5 inputs (median 0.9 s against 1.6 s for Sonnet 4.6) with fewer output tokens and about a third of the price per token, and Sonnet was better only where the test had no case figures, which the app always sends.

Model for photos: global.anthropic.claude-sonnet-4-6. Why: it read the bare-wires photo right 14 of 14 times, where Haiku 5.5 missed it 4 times in 14, and it was faster than Sonnet 5.5, so we accept about 1 cent per photo report. Text stays on Claude Haiku 5.5.

## Go back to the last working version

Every version is a merge on `main`, and the deploy always builds `main`. To go back, open the latest merged pull request on GitHub and press **Revert**, merge the revert, then run **Actions → Deploy SolarFix → Run workflow** with **deploy** ticked.

The design, verification and preview guide is in [docs/solarfix/review.md](docs/solarfix/review.md).

## Conversational energy planner

The Energy Planner works manually offline. The local Python server also provides text forecasting.
See [Planner setup and engineering notes](docs/solarfix/forecaster.md) for live Bedrock access, trial mode, data use and limits.

## Run the preview

The local preview runs with fixture responses and needs no AWS credentials.

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and Node.js 24 or later. From the repository root, run the following commands.

```powershell
uv sync --locked --project src
npm ci --prefix web
npm run build --prefix web
uv run --project src python -m solarfix.local
```

Open [http://127.0.0.1:8765/](http://127.0.0.1:8765/). Choose **Report a problem**, then **Rainy days**, then **Get assessment**. The fixture returns B with an estimated 1,630 Wh, or 54.3% of the daily allowance. Ask “How much energy was used?” in chat. The **Sparks** demo returns C, High, a technician report, and fixed safety messages.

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

The [manual GitHub workflow](.github/workflows/deploy.yml) tests and packages the app and validates its AWS SAM template. With **deploy** enabled, it uploads the Lambda package to your S3 artifact bucket, deploys `SolarFixPreview`, and publishes the website to the stack's private site bucket. CloudFront serves the site and routes `/diagnose` and `/chat` through a regional REST API to one Python 3.12 Lambda. DynamoDB holds expiring case summaries and diagnosis counters. Lambda sends sanitized text to Bedrock using Anthropic Messages on `bedrock-runtime`. Photos are omitted from model calls until local image privacy screening is verified. [AWS SAM deploy](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-cli-command-reference-sam-deploy.html)

The AWS preview's place search uses MET Malaysia district forecasts. A place is first looked up exactly in the 546 [SARES villages](config/sares-villages.json) and the district names (Rh, Sg, Ng, Bkt, Kpg and Btg count as Rumah, Sungai, Nanga, Bukit, Kampung and Batang). Only a name that is not found goes to the AI district step, with the village list in its prompt; it suggests up to three districts, and the resident confirms one before its weather is used. Reports never wait for this: `/diagnose` uses the exact lookup or the signed weather of the district the resident confirmed.

A report whose "What happened?" or "Recent weather and usage" has no word SolarFix knows (such as "asdfgh" or "???") gets only "Invalid input. Please try again.", before any AI call and without follow-up questions. Forecast calls have a separate API usage plan. Numeric solar estimates require verified coordinates in the [district catalog](config/districts.json).

1. Verify the selected Claude profiles in Bedrock for the target account and Region and check the account's inference logging and retention settings. Global inference profiles can process requests outside the source Region. Use synthetic cases for the preview. The Malaysia tutorial sandbox uses Haiku 4.5 and Sonnet 4.6. [Sandbox model access](https://docs.eliteacademy.id/tutorials/partyrock-to-aws/tutorial.html) · [AWS global inference](https://docs.aws.amazon.com/bedrock/latest/userguide/global-cross-region-inference.html)
2. Create or reuse a private S3 artifact bucket in the target Region. Keep **Block Public Access** enabled. Save its name for `SAM_DEPLOY_BUCKET`. [Tutorial deployment bucket](https://docs.eliteacademy.id/tutorials/partyrock-to-aws/tutorial.html)
3. Use the AWS OIDC role that trusts the `main` branch of `AI-RIZZ/solarfix`. The trust policy audience is `sts.amazonaws.com` and the subject is `repo:AI-RIZZ@365876163/solarfix@1486580660:ref:refs/heads/main`. In **IAM → Roles → solarfix-github-deployer → Permissions**, use the [SAM deployer permissions policy](infra/sam-deployer-policy.json) as an inline policy. Replace `AWS_ACCOUNT_ID`, `AWS_REGION`, and `SAM_DEPLOY_BUCKET` throughout the JSON with your target account ID, Region, and artifact bucket name. If you created an inline policy to assume the old CDK roles, edit that policy and paste the SAM policy in its place. Also attach the [extra deployer permissions](infra/sam-deployer-extras-policy.json) (guardrail and alarms) as the managed policy `SolarFixDeployExtras`. **This role and its policies are for the hackathon only: remove them on 19 December 2026.** [GitHub OIDC](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws) · [IAM inline policies](https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_manage-attach-detach.html)
4. Set these repository variables in **Settings → Secrets and variables → Actions → Variables**.

   | Variable | Value |
   | --- | --- |
   | `AWS_ROLE_ARN` | The AWS role ARN for GitHub OIDC |
   | `AWS_REGION` | Defaults to `ap-southeast-5` |
   | `SAM_DEPLOY_BUCKET` | Name of the private S3 artifact bucket |
   | `SOLARFIX_PRIMARY_MODEL` | `global.anthropic.claude-haiku-5-5` or `global.anthropic.claude-haiku-4-5-20251001-v1:0` |
   | `SOLARFIX_REFUSAL_MODEL` | `global.anthropic.claude-sonnet-5-5` for Haiku 5.5 or `global.anthropic.claude-sonnet-4-6` for Haiku 4.5 |
   | `SOLARFIX_ALARM_EMAIL` | Email for the refused-request and server-error alarms. Click **Confirm subscription** in the first AWS email |

5. On the default branch, open **Actions → Deploy SolarFix → Run workflow**. Run with **deploy** unchecked to test and validate the template. After approving the preview deployment, start a run with **deploy** checked. Anyone with the CloudFront URL from the run summary can open the preview. Try a new synthetic case, a follow-up question, and the Sparks case. [GitHub manual workflows](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)
6. Create the USD 20 budget once, in AWS CloudShell. CloudFormation can't create budgets in ap-southeast-5, so it isn't in the template. Replace the account ID and email:

   ```bash
   aws budgets create-budget --account-id AWS_ACCOUNT_ID --budget '{"BudgetName":"SolarFixPreview-budget","BudgetLimit":{"Amount":"20","Unit":"USD"},"TimeUnit":"MONTHLY","BudgetType":"COST","CostTypes":{"IncludeCredit":false,"IncludeRefund":false}}' --notifications-with-subscribers '[{"Notification":{"NotificationType":"ACTUAL","ComparisonOperator":"GREATER_THAN","Threshold":50,"ThresholdType":"PERCENTAGE"},"Subscribers":[{"SubscriptionType":"EMAIL","Address":"EMAIL"}]},{"Notification":{"NotificationType":"ACTUAL","ComparisonOperator":"GREATER_THAN","Threshold":75,"ThresholdType":"PERCENTAGE"},"Subscribers":[{"SubscriptionType":"EMAIL","Address":"EMAIL"}]}]'
   ```

   Then add an email at 100% of actual spending, and one when AWS forecasts the month will end above USD 20. AWS needs some weeks of spending history before the forecast alert works:

   ```bash
   aws budgets create-notification --account-id AWS_ACCOUNT_ID --budget-name SolarFixPreview-budget --notification NotificationType=ACTUAL,ComparisonOperator=GREATER_THAN,Threshold=100,ThresholdType=PERCENTAGE --subscribers SubscriptionType=EMAIL,Address=EMAIL
   aws budgets create-notification --account-id AWS_ACCOUNT_ID --budget-name SolarFixPreview-budget --notification NotificationType=FORECASTED,ComparisonOperator=GREATER_THAN,Threshold=100,ThresholdType=PERCENTAGE --subscribers SubscriptionType=EMAIL,Address=EMAIL
   ```

   Budgets only send emails; they never stop the app or its spending.

Bedrock may need up to approximately 90 seconds to compile a new output schema. The first request for a schema can time out within the preview's request deadline. The [task plan](.kiro/specs/solarfix-bedrock/tasks.md) tracks AWS account verification, live smoke, native-speaker review, and resident release. [AWS structured outputs](https://docs.aws.amazon.com/bedrock/latest/userguide/structured-output.html)

## Banner

The [static banner](web/public/longhouse.webp) was generated with the built-in image tool from the original SolarFix brief. The final prompt asked for a wide, softly painterly travel-poster illustration of a traditional Sarawak longhouse with a blue solar-panel roof, centered beside a quiet river with palms and misty rainforest hills under a golden sky, in olive, pine green, yellow, and cream. The artwork contains no people or lettering.
## Interface credits

SolarFix bundles [Lucide icons](https://lucide.dev/) under the ISC License. The icons derived from Feather are covered by the MIT License. The [bundled licence notice](web/public/lucide-license.txt) includes both copyright and permission notices.

Weather lookups use public district reference points. Forty points are derived from the interior of the 2020 Malaysia ADM2 polygons from [geoBoundaries and City Population](https://www.geoboundaries.org/api/current/gbOpen/MYS/ADM2/) (CC BY 3.0). The five districts added since then use their namesake settlements in the [GeoNames Malaysia gazetteer](https://download.geonames.org/export/dump/) (CC BY 4.0). The points represent districts, and the Open-Meteo radiation values are area estimates.

Live photo analysis defaults to off in the deployment workflow. Enable the `photo_analysis` input only after confirming that Bedrock invocation logging and API Gateway payload tracing are disabled in the deployment account. Offline reports are saved without photos or the village field and sent when SolarFix is open with a connection.

Around me uses a separate API, Lambda and seven-day DynamoDB table. The Area API has a shared usage plan and applies a temporary per-IP limit in Lambda memory to requests that reach the origin. CloudFront can serve cached aggregates without invoking Lambda. Add the scoped changes in the [SAM deployer policy](infra/sam-deployer-policy.json) before release. The [deployment review](.kiro/specs/around-me/deployment-review.md) documents the permissions, Secrets Manager key and revised cost estimate. Real longhouse codes are still TODO in the [registry](config/longhouses.json).
