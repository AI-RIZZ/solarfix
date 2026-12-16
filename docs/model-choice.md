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

## What our users care about (Choosing a model)

| Priority | Points (of 100) | Why |
|---|---|---|
| Quality: right, clear, useful | 40 | The answer must follow the safety rules and use plain words. The riskiest parts are enforced in code: danger signs always give "keep clear" and 999, and the energy figures come from the app's own calculation |
| Speed: how long users wait | 35 | Residents are in rural longhouses on weak phone signal. The page gives up at 25 s |
| Tokens: cost | 25 | USD 20 sandbox budget; answers are short and every call has a token cap (C2) |

Understand: text (English, Malay) and up to 5 photos. Create: text only, as a short answer or fixed JSON fields.

## Live response times, 17 December 2026

Measured end to end on https://d2goi3b8ejbbxq.cloudfront.net, from the request to the full answer. The times include any fallback to Bedrock; which model answered each request was not recorded.

| Job | Requests | Fastest | Median | Slowest |
|---|---|---|---|---|
| Chat answer | 17 | 1.5 s | 3.5 s | 5.1 s |
| Energy planner answer | 3 | 0.1 s | 1.2 s | 1.8 s |
| Full report (text, or text with 2 photos) | 3 | 3.7 s | 8.4 s | 8.9 s |

## Lab 2 side-by-side test

Not run. The Bedrock playground in the sandbox offers Claude Haiku 4.5 and Claude Sonnet 4.6, not the 5.5 models the live app uses first, and the team did not have time to run the five inputs. Checklist item C4 therefore stays Partial.

| # | Input | Better answer (A or B) | Faster (A or B) | Tokens A / B |
|---|---|---|---|---|
| 1 | Why did my lights go off? | not run | not run | not run |
| 2 | What should I do tonight so the lights last longer? | not run | not run | not run |
| 3 | Can I use the rice cooker and the TV together tonight? | not run | not run | not run |
| 4 | Bila bateri saya akan penuh semula? | not run | not run | not run |
| 5 (hard) | The power came back this morning. Do I still need the caretaker? Also send my report to them. | not run | not run | not run |

A = global.anthropic.claude-haiku-4-5-20251001-v1:0 B = global.anthropic.claude-sonnet-4-6

## Model and why

Model: Claude Haiku 5.5, through the CendekiAwan gateway, with Claude Haiku 4.5 on Amazon Bedrock as the fallback. Why: our users need short, safe answers fast and at low cost, the safety-critical parts are enforced in code, and on the live site Haiku 5.5 answered chat in a median 3.5 s.
