# Well-Architected review: AI-RIZZ, SolarFix

Date: 17 December 2026, 15:20 MYT · Commit: 794d815 · Account: team sandbox (ID not shown) · Region: ap-southeast-5

SolarFix helps families in off-grid SARES solar homes in Sarawak when their power goes wrong. Models: Claude Haiku 5.5 through the CendekiAwan gateway for text, GPT-6 Luna as its backup; on Bedrock `global.anthropic.claude-haiku-4-5-20251001-v1:0` as the text fallback, and `global.anthropic.claude-sonnet-4-6` for **all photos** (moved back from Haiku 5.5 at 13:44, [why](model-choice.md#photos-haiku-55-sonnet-55-or-sonnet-46-17-december)) and one retry after a refusal. Live app: https://d2goi3b8ejbbxq.cloudfront.net, stack `SolarFixPreview`, last deployed 15:18 MYT. Every evidence cell links to its file; this run's tests are in [evidence/2026-12-17/final-check](evidence/2026-12-17/final-check/README.md).

## Summary
- Must items: 12 of 12 Met · Passes: Yes
- Should items: 7 of 7 Met
- Since the last review: 1 improved (S3: nonsense input now gets "Invalid input. Please try again."), 0 got worse. The weather district is now found for 545 of 546 SARES villages, none wrong. Photos stay on Sonnet 4.6 (bare wires 24 of 24).
- Live checks for 14.30: S1, S2, S3 (mentors try the app); T4 is run by the team

## Top 5 fixes
1. **S2: Guardrail runs as DRAFT** (Must, effort S)
   - Problem: the app uses the working draft, so a console edit changes it at once.
   - Fix: publish a numbered guardrail version and pass that version in the code.
2. **S2: A failed gateway guardrail check lets the answer through** (Must, effort S)
   - Problem: if `ApplyGuardrail` itself errors, the gateway answer is kept; only a log line is written.
   - Fix: on a failed check, answer from Bedrock, which carries the guardrail.
3. **C1: Budget 60% used** (Must, effort S)
   - Problem: USD 12.06 of USD 20 is spent; forecast USD 13.62; the 50% alert has fired.
   - Fix: practise with text reports and the planner; keep photo reports for the demo.
4. **C4: Haiku 5.5 not in the five-input test** (Should, effort S)
   - Problem: the playground has no Haiku 5.5, so Haiku 4.5 stood in for it.
   - Fix: run the five Lab 2 inputs on Haiku 5.5 through the gateway and add them.
5. **T4: No test that photo notes follow the page language** (Should, effort S)
   - Problem: before the 08:15 deploy, notes on one photo came out in Malay on the English page.
   - Fix: add a test that photo notes follow the page language.

Also needed to pass: none

## Safe
| ID | Level | Status | Evidence | Fix | Since last |
|---|---|---|---|---|---|
| S1 | Must | Met | https only; http:// gives 403 ([12:57 screenshot](evidence/2026-12-17/final-check/screens/after-s1-http.png)) | - | same |
| S2 | Must | Met | [Guardrail](../infra/template.yaml) READY; questions and answers checked ([guardrail.py](../src/solarfix/guardrail.py)); [refusals 12:58](evidence/2026-12-17/final-check/screens/after-s2-hateful.png) | Publish a version; fail closed | same |
| S3 | Must | Met | [Empty refused](evidence/2026-12-17/final-check/screens/after-s3-empty.png); [2,100 characters refused](evidence/2026-12-17/second-stage-vs-finalised/aws-and-repo/s3-both.json); [nonsense gets "Invalid input"](evidence/2026-12-17/input-check-and-district/live/nonsense-symptoms.png) | - | improved |
| S4 | Must | Met | `main` searched: no keys ([check](evidence/2026-12-17/second-stage-vs-finalised/aws-and-repo/repo-finalised.txt)) | - | same |
| S5 | Should | Met | [Role](../infra/template.yaml): own logs, table, guardrail; two models; gateway only | - | same |
| S6 | Should | Met | [AI notice](evidence/2026-12-17/final-check/screens/after-s6-notice.png) under answers; FAQ and legal pages | - | same |
| S7 | Should | Met | GitHub OIDC role, 1-hour sessions, removal 19 Dec ([README](../README.md)) | - | same |

## Stable
| ID | Level | Status | Evidence | Fix | Since last |
|---|---|---|---|---|---|
| T1 | Must | Met | Time limits; Haiku 5.5 → GPT-6 Luna → Haiku 4.5 ([gateway.py](../src/solarfix/gateway.py), [models](model-choice.md)) | - | same |
| T2 | Must | Met | [Usage plans](../infra/template.yaml): 2 a second, 1,000 a day; forecast 5/10 | - | same |
| T3 | Must | Met | Revert, then run Deploy ([README steps](../README.md#go-back-to-the-last-working-version)) | - | same |
| T4 | Should | Met | After 13:53 deploy: 18 steps, 8 judge photos, bare wires 10/10 ([results](evidence/2026-12-17/final-check/after-deploy/README.md)); after 15:18 deploy: nonsense input, district lookup, rainy report ([results](evidence/2026-12-17/input-check-and-district/README.md)) | Add photo language test | same |

## Cost-controlled
| ID | Level | Status | Evidence | Fix | Since last |
|---|---|---|---|---|---|
| C1 | Must | Met | Budget USD 20, four alerts; USD 12.06 spent ([live read](evidence/2026-12-17/final-check/aws-live-read.txt)) | Keep practice to text reports | same |
| C2 | Must | Met | `maxTokens` on every call: 1,024 reports, 900 planner ([bedrock.py](../src/solarfix/bedrock.py)) | - | same |
| C3 | Must | Met | No EC2, NAT, databases or load balancers ([template](../infra/template.yaml)) | - | same |
| C4 | Should | Met | [model-choice.md](model-choice.md): Lab 2 table; photo test of three models; model lines | Add Haiku 5.5 to the test | same |
| C5 | Should | Met | 2 log groups keep 7 days ([live read](evidence/2026-12-17/final-check/aws-live-read.txt)) | - | same |

## Documented
| ID | Level | Status | Evidence | Fix | Since last |
|---|---|---|---|---|---|
| O1 | Must | Met | Two alarms OK at 12:58; email confirmed ([live read](evidence/2026-12-17/final-check/aws-live-read.txt)) | - | same |
| O2 | Must | Met | [README](../README.md): what it does, diagram, go back, deploy | - | same |
| O3 | Should | Met | Prompts in [bedrock.py](../src/solarfix/bedrock.py); [Day 2 spec](../.kiro/specs/energy-planner-chat/requirements.md) plus four change specs | - | same |

## Unknown items: what to show us
- None. Evidence is in [docs/evidence/](evidence/), [2026-12-17](evidence/2026-12-17/README.md), [second-stage vs finalised](evidence/2026-12-17/second-stage-vs-finalised/README.md) and [final check](evidence/2026-12-17/final-check/README.md).

## Questions for the team
- S2: should we publish a numbered guardrail version before the 16.30 lock?
- The 8 December stack `SolarFixVarick` is still running, with no guardrail or alarms. Delete it after judging?

## History
| Date | Commit | Must Met | Should Met |
|---|---|---|---|
| 17 Dec, 15:20 (deployed 15:18 after a 5-minute outage from a missing packaged file, fixed in 794d815; live: nonsense gets only "Invalid input", Kapit found for a misspelt longhouse with the resident confirming, rainy report still B; [results](evidence/2026-12-17/input-check-and-district/README.md)) | 794d815 | 12/12 | 7/7 |
| 17 Dec, 15:00 (nonsense input gets "Invalid input. Please try again." with no AI call; weather district by exact SARES village lookup, AI only for names not found; 1,457 Python tests, smoke 10/10, red-team 12/12; checked read-only by Claude Code) | fa111bd | 12/12 | 7/7 |
| 17 Dec, 13:50 (final check: all tests re-run; photos moved back to Sonnet 4.6 after Haiku 5.5 missed bare wires; checked read-only against this prompt by Claude Code) | 7935426 | 12/12 | 7/7 |
| 17 Dec, 12:10 (after 10:26 deploy: guardrail answer check, GPT-6 Luna backup; checked read-only against this prompt by Claude Code) | aa96407 | 12/12 | 7/7 |
| 17 Dec, 08:30 (after final deploy, prompt-attack filter added) | 4ee1214 | 12/12 | 7/7 |
| 17 Dec, 07:40 (O3 prompts in one file, C4 Lab 2 run, 8 judge photos) | 83b9e30 | 12/12 | 7/7 |
| 17 Dec, 07:30 (T4 screenshots, Day 2 spec, model line) | d046a2d | 12/12 | 5/7 |
| 17 Dec, 01:31 (Day 2 improvement merged without its spec) | 99fff26 | 12/12 | 5/7 |
| 16 Dec, 22:58 (guardrail, alarms, budget, README added) | not recorded | 12/12 | 6/7 |
| 16 Dec, about 22:00 (first review, `docs/checklist-review-2026-12-16.md`) | not recorded | 8/12 | - |
