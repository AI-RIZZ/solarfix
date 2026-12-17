# Model choice

Which Claude models SolarFix uses, and why. Checklist item C4.

## The choice

| Job | Model | Where it runs |
|---|---|---|
| Reports, chat, the energy planner, the Around me sentence | Claude Haiku 5.5 | CendekiAwan AI gateway (`SOLARFIX_GATEWAY_MODEL = haiku-5.5`) |
| Backup for reports, chat, the energy planner, the weather place lookup and the Around me sentence when Haiku 5.5 fails quickly on the gateway | OpenAI GPT-6 Luna | CendekiAwan AI gateway (`SOLARFIX_GATEWAY_BACKUP_MODEL = gpt-6-luna`) |
| The same jobs when the gateway is slow, refuses or is used up | Claude Haiku 4.5 | Amazon Bedrock (`SOLARFIX_PRIMARY_MODEL`) |
| One retry when a chat answer or a planner answer is refused | Claude Sonnet 4.6, asked directly, not through the gateway | Amazon Bedrock (`SOLARFIX_REFUSAL_MODEL`) |
| Reading photos | Claude Haiku 5.5 on the gateway, then Claude Sonnet 4.6 on Bedrock, then Claude Haiku 4.5 on Bedrock after a quick failure | Gateway first, then Bedrock (`PhotoModel`, then `SOLARFIX_PRIMARY_MODEL`) |

## Why

- **The job is short and structured.** Each report is a few sentences that must come back as a fixed set of fields (cause, what to do now, evidence). A small, fast model does this well, so we use Haiku, not a larger model.
- **Speed matters on a slow phone signal.** On the live site on 16 December, reports came back in 1.6 to 7.6 seconds (7.6 s for a report with 2 photos), chat answers in 3 to 5 seconds, and planner answers in 1 to 5 seconds.
- **Cost.** Haiku costs less per request than Sonnet, which helps keep the team inside the USD 20 sandbox credit.
- **Haiku 5.5 through the gateway.** The sandbox account can't call the 5.5 models on Bedrock, so the newer Haiku 5.5 is reached through the CendekiAwan gateway. Bedrock keeps the app working when the gateway is down or out of quota.
- **GPT-6 Luna as the gateway backup for text.** In the 17 December gateway tests it cost the same per token as Haiku 5.5, was the fastest on every input (1.5 to 3.5 s) and gave short, honest answers. It is tried only when Haiku 5.5 fails quickly (for the energy planner, within 2 seconds), never after a timeout, a refusal or a spent quota, and never for photos, because it left out the danger field once in each photo set. Grok 4.7 (empty answers, 8 to 48 s), gpt-oss-120b (stated a visit status it was never given) and Sonnet 5.5 on the gateway (about 20 times the price) were not chosen.
- **Haiku 4.5 as the last photo backup.** If Sonnet 4.6 fails quickly on a photo, Haiku 4.5 on Bedrock tries once, if there is still time. Haiku reads photos less well, but a weaker reading is better than none.
- **When no model answers.** A report still gives the resident a report to copy for the caretaker, built from their own words. The energy planner falls back to the app's own offline reader. The weather place lookup asks for another place name, and the Around me report is counted without its extra sentence.
- **Sonnet only as a backup.** On Bedrock, Sonnet 4.6 handles the one retry after a refusal and reads photos. Haiku 4.5 and Sonnet 4.6 are the pair the sandbox offers on Bedrock.

## How it was tested

- [Prompt tests](prompt-tests.md): Lab 1 everyday inputs and attacks. The attacks were fixed with Claude Haiku 4.5 on Bedrock, then all held again on the live site, where chat asks Claude Haiku 5.5 through the gateway first.
- [Three-browser test](test-report-2026-12-16.md) and the [16 December test results](test-results-2026-12-16.md): everyday reports, attacks, photos and the planner on the live site, with Haiku 5.5 through the gateway and Bedrock as the fallback.
- [Local smoke](../evals/reports/local-smoke.md) and [local red-team](../evals/reports/local-red-team.md) evaluations.

A side-by-side Lab 2 table comparing two models on the same inputs was not saved in this repository. If the team has it, add it here.
