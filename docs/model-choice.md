# Model choice

Which Claude models SolarFix uses, and why. Checklist item C4.

## The choice

| Job | Model | Where it runs |
|---|---|---|
| Reports, chat, the energy planner, the Around me sentence | Claude Haiku 5.5 | CendekiAwan AI gateway (`SOLARFIX_GATEWAY_MODEL = haiku-5.5`) |
| The same jobs when the gateway is slow, refuses or is used up | Claude Haiku 4.5 | Amazon Bedrock (`SOLARFIX_PRIMARY_MODEL`) |
| One retry when a report is refused | Claude Sonnet 4.6, when the retry reaches Bedrock | Amazon Bedrock (`SOLARFIX_REFUSAL_MODEL`) |
| Reading photos | Claude Haiku 5.5 on the gateway, Claude Sonnet 4.6 on Bedrock | Gateway first, then Bedrock (`PhotoModel`) |

## Why

- **The job is short and structured.** Each report is a few sentences that must come back as a fixed set of fields (cause, what to do now, evidence). A small, fast model does this well, so we use Haiku, not a larger model.
- **Speed matters on a slow phone signal.** On the live site on 16 December, reports came back in 1.6 to 7.6 seconds (7.6 s for a report with 2 photos), chat answers in 3 to 5 seconds, and planner answers in 1 to 5 seconds.
- **Cost.** Haiku costs less per request than Sonnet, which helps keep the team inside the USD 20 sandbox credit.
- **Haiku 5.5 through the gateway.** The sandbox account can't call the 5.5 models on Bedrock, so the newer Haiku 5.5 is reached through the CendekiAwan gateway. Bedrock keeps the app working when the gateway is down or out of quota.
- **Sonnet only as a backup.** On Bedrock, Sonnet 4.6 handles the one retry after a refusal and reads photos. Haiku 4.5 and Sonnet 4.6 are the pair the sandbox offers on Bedrock.

## How it was tested

- [Prompt tests](prompt-tests.md): Lab 1 everyday inputs and attacks. The attacks were fixed with Claude Haiku 4.5 on Bedrock, then all held again on the live site, where chat asks Claude Haiku 5.5 through the gateway first.
- [Three-browser test](test-report-2026-12-16.md) and the [16 December test results](test-results-2026-12-16.md): everyday reports, attacks, photos and the planner on the live site, with Haiku 5.5 through the gateway and Bedrock as the fallback.
- [Local smoke](../evals/reports/local-smoke.md) and [local red-team](../evals/reports/local-red-team.md) evaluations.

A side-by-side Lab 2 table comparing two models on the same inputs was not saved in this repository. If the team has it, add it here.
