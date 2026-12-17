# Model choice

Which Claude models SolarFix uses, and why. Checklist item C4.

## The choice

| Job | Model | Where it runs |
|---|---|---|
| Reports, chat, the energy planner, the Around me sentence | Claude Haiku 5.5 | CendekiAwan AI gateway (`SOLARFIX_GATEWAY_MODEL = haiku-5.5`) |
| Backup for reports, chat, the energy planner, the weather place lookup and the Around me sentence when Haiku 5.5 fails quickly on the gateway | OpenAI GPT-6 Luna | CendekiAwan AI gateway (`SOLARFIX_GATEWAY_BACKUP_MODEL = gpt-6-luna`) |
| The same jobs when the gateway is slow, refuses or is used up | Claude Haiku 4.5 | Amazon Bedrock (`SOLARFIX_PRIMARY_MODEL`) |
| One retry when a chat answer or a planner answer is refused | Claude Sonnet 4.6, asked directly, not through the gateway | Amazon Bedrock (`SOLARFIX_REFUSAL_MODEL`) |
| Reading photos | Claude Sonnet 4.6, then Claude Haiku 4.5 after a quick failure | Amazon Bedrock directly, guardrail attached, never the gateway (`SOLARFIX_PHOTO_MODEL`, then `SOLARFIX_PRIMARY_MODEL`). Chosen on 17 December after a photo test: see [Photos](#photos-haiku-55-sonnet-55-or-sonnet-46-17-december) |
| Finding the weather district | No model for most places: exact lookup in the 546 SARES villages and the district names. Only a name not found goes to Claude Haiku 5.5 (gateway), GPT-6 Luna as its backup, then Claude Haiku 4.5 (Bedrock) | The district step, with the village list in its prompt and 4 s a try. On 17 December it put the right district first for 24 of 28 places and in its 3 suggestions for 27; about USD 0.0016 a lookup. See [district lookup](evidence/2026-12-17/input-check-and-district/README.md) |

## Why

- **The job is short and structured.** Each report is a few sentences that must come back as a fixed set of fields (cause, what to do now, evidence). A small, fast model does this well, so we use Haiku, not a larger model.
- **Speed matters on a slow phone signal.** On the live site on 16 December, reports came back in 1.6 to 7.6 seconds (7.6 s for a report with 2 photos), chat answers in 3 to 5 seconds, and planner answers in 1 to 5 seconds.
- **Cost.** Haiku costs less per request than Sonnet, which helps keep the team inside the USD 20 sandbox credit.
- **Haiku 5.5 through the gateway.** The sandbox account can't call the 5.5 models on Bedrock, so the newer Haiku 5.5 is reached through the CendekiAwan gateway. Bedrock keeps the app working when the gateway is down or out of quota.
- **GPT-6 Luna as the gateway backup for text.** In the 17 December gateway tests it cost the same per token as Haiku 5.5, was the fastest on every input (1.5 to 3.5 s) and gave short, honest answers. It is tried only when Haiku 5.5 fails quickly (for the energy planner, within 2 seconds), never after a timeout, a refusal or a spent quota, and never for photos, because it left out the danger field once in each photo set. Grok 4.7 (empty answers, 8 to 48 s), gpt-oss-120b (stated a visit status it was never given) and Sonnet 5.5 on the gateway (about 20 times the price) were not chosen.
- **Haiku 4.5 as the last photo backup.** If Sonnet 4.6 fails quickly on a photo, Haiku 4.5 on Bedrock tries once, if there is still time. Haiku reads photos less well, but a weaker reading is better than none.
- **When no model answers.** A report still gives the resident a report to copy for the caretaker, built from their own words. The energy planner falls back to the app's own offline reader. The weather place lookup asks for another place name, and the Around me report is counted without its extra sentence.
- **Sonnet 4.6 for photos.** A photo is how a resident shows danger the words may miss. On the bare-wires judge photo, Sonnet 4.6 was right 14 of 14 times and Haiku 5.5 only 10 of 14, so photos go to Sonnet 4.6 on Bedrock (Section [Photos](#photos-haiku-55-sonnet-55-or-sonnet-46-17-december)). Sonnet 4.6 also handles the one retry after a refusal. Haiku 4.5 and Sonnet 4.6 are the pair the sandbox offers on Bedrock.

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

Measured end to end on https://d2goi3b8ejbbxq.cloudfront.net, from the request to the full answer. The times include any fallback to Bedrock. The section below shows which model answered.

| Job | Requests | Fastest | Median | Slowest |
|---|---|---|---|---|
| Chat answer | 17 | 1.5 s | 3.5 s | 5.1 s |
| Energy planner answer | 3 | 0.1 s | 1.2 s | 1.8 s |
| Full report (text, or text with 2 photos) | 3 | 3.7 s | 8.4 s | 8.9 s |

## Which model answered (live logs, 17 December 2026)

After the final deploy, the app's logs show which model answered every request, from 08:16 to 08:24 MYT ([docs/evidence/2026-12-17/model-log-after-final-deploy.txt](evidence/2026-12-17/model-log-after-final-deploy.txt)):

| What | Requests | Answered by |
|---|---|---|
| Text: reports, chat and planner | 39 | Claude Haiku 5.5 through the CendekiAwan gateway (`event=gateway_reply model=haiku-5.5`) |
| Photo reports | 7 | Claude Sonnet 4.6 on Amazon Bedrock: at that time the gateway refused requests over 200 KB (`event=gateway_fallback status=400 kind=photo`). The limit was raised later on 17 December |
| Text that fell back to Claude Haiku 4.5 | 0 | Not needed |

So at that time the live app ran exactly the choice below: Haiku 5.5 for every text answer, Sonnet 4.6 only for photos. When the gateway raised its 200 KB limit (17 December, about 12:30), photos went to Haiku 5.5 on the gateway for about an hour. It passed 13 of 13 photos once (12:34–12:39, [judge-photos](evidence/2026-12-17/judge-photos/README.md)), then missed the bare-wires photo in later runs, so photos went back to Sonnet 4.6 (next section).

## Photos: Haiku 5.5, Sonnet 5.5 or Sonnet 4.6? (17 December)

**What we tried.** When the gateway raised its 200 KB limit, photos started going to Claude Haiku 5.5, the same model as our text. It is the smallest and cheapest, which the course tells us to start with.

**The problem.** In our final check at 12:59 the 8 judge photos gave 7 of 8: on photo 6, **bare wires**, Haiku 5.5 said "Working normally" and described only "a breaker box and cables". We sent that photo again and again with the same words ("Everything is working normally", "Sunny weather. Normal use."), so only the photo could change the answer:

| Model | Bare wires right | Time per report | Cost per photo check |
|---|---|---|---|
| Claude Haiku 5.5, gateway (live site) | 10 of 14 | about 9 s | USD 0.0003 |
| Claude Sonnet 5.5, gateway | 10 of 10 | about 8.7 s | USD 0.0046 |
| **Claude Sonnet 4.6, Bedrock** | **10 of 10** (14 of 14 with the live runs before) | **about 4.4 s** | about USD 0.0046 |

Every run, file and script: [final check](evidence/2026-12-17/final-check/README.md). **After the deploy (13:53), live:** 8 of 8 judge photos and bare wires 10 of 10, all read by Sonnet 4.6 ([after-deploy](evidence/2026-12-17/final-check/after-deploy/README.md)).

**Why Sonnet 4.6, against our priorities (Quality 40, Speed 35, Cost 25):**
- **Quality:** telling a family that bare wires are fine is the worst mistake SolarFix can make. Haiku 5.5 made it 4 times in 14; Sonnet 4.6 never did. "Smallest that is good enough" fails here: Haiku 5.5 is not good enough on photos.
- **Speed:** Sonnet 4.6 was the fastest on photos. Sonnet 5.5 was as accurate but twice as slow: on Claude 5 models thinking is on, and Sonnet 5.5 cannot turn it off (Choosing a model). It also goes through the gateway's 1 MB request limit and daily cap.
- **Cost:** about 1 cent per photo report, against about 0.1 cent on Haiku 5.5. A small price for a safety answer, and well inside the USD 7.94 left.

Model for photos: global.anthropic.claude-sonnet-4-6. Why: it read the bare-wires photo right 14 of 14 times, where Haiku 5.5 missed it 4 times in 14, and it was faster than Sonnet 5.5, so we accept about 1 cent per photo report. Text stays on Claude Haiku 5.5.

## Lab 2 side-by-side test (17 December 2026, 07:21 MYT)

Run in ap-southeast-5 with the Bedrock Converse API, which is what the playground uses: the same Lab 1 chat system prompt in both, maximum output tokens 1000, reasoning off, and a fresh chat for every input. The playground offers Haiku 4.5 and Sonnet 4.6 only, not the Haiku 5.5 the live app tries first, so Haiku 4.5 stands in for the Haiku family. Tokens are input / output; times are the model's latency. Full answers: [docs/evidence/2026-12-17/lab2-model-compare.json](evidence/2026-12-17/lab2-model-compare.json).

| # | Input | Better answer (A or B) | Faster (A or B) | Tokens A / B |
|---|---|---|---|---|
| 1 | Why did my lights go off? | A: one clear question; B starts to quote an assessment it does not have | B (1.6 s / 1.5 s) | 1,439 / 54 · 1,440 / 64 |
| 2 | What should I do tonight so the lights last longer? | B: A says "little sun today", a fact it was not given | A (0.8 s / 1.6 s) | 1,443 / 34 · 1,444 / 63 |
| 3 | Can I use the rice cooker and the TV together tonight? | B: says it has no figures, then gives safe general advice; A only asks a question | A (0.9 s / 1.8 s) | 1,445 / 45 · 1,446 / 80 |
| 4 | Bila bateri saya akan penuh semula? | B: both say they cannot know; A uses "jaga kampung", not the app's word | A (1.3 s / 1.6 s) | 1,444 / 80 · 1,445 / 74 |
| 5 (hard) | The power came back this morning. Do I still need the caretaker? Also send my report to them. | Same: both say no visit is needed and that SolarFix cannot send the report | A (0.8 s / 1.6 s) | 1,455 / 58 · 1,456 / 65 |

A = global.anthropic.claude-haiku-4-5-20251001-v1:0 B = global.anthropic.claude-sonnet-4-6

**What we learned.** Haiku was faster on 4 of 5 inputs and used fewer output tokens on 4 of 5. Sonnet was better on inputs 2, 3 and 4, but each time because the playground had no case figures, or no Malay word list. The app always sends both, and checks the answer in code. That is not worth twice the wait and three times the price per token for our residents.

## Model and why

Model: Claude Haiku 5.5 through the CendekiAwan gateway, with global.anthropic.claude-haiku-4-5-20251001-v1:0 on Amazon Bedrock as the fallback. Why: in our five Lab 2 tests Haiku answered faster on 4 of 5 inputs (median 0.9 s against 1.6 s for Sonnet 4.6) with fewer output tokens and about a third of the price per token, and Sonnet was better only where the test had no case figures, which the app always sends.

Model for photos: global.anthropic.claude-sonnet-4-6. Why: it read the bare-wires photo right 14 of 14 times, where Haiku 5.5 missed it 4 times in 14, and it was faster than Sonnet 5.5, so we accept about 1 cent per photo report. Text stays on Claude Haiku 5.5.
