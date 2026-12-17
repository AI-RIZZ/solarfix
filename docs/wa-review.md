# Well-Architected review: AI-RIZZ, SolarFix

Date: 17 December 2026, 12:10 MYT · Commit: aa96407 · Account: team sandbox (ID not shown) · Region: ap-southeast-5

SolarFix helps families in off-grid SARES solar homes in Sarawak when their power goes wrong. Models: Claude Haiku 5.5 through the CendekiAwan gateway, GPT-6 Luna as the gateway backup; on Bedrock `global.anthropic.claude-haiku-4-5-20251001-v1:0`, and `global.anthropic.claude-sonnet-4-6` for photos the gateway does not read (Haiku 5.5 reads them first) and one retry after a refusal. Live app: https://d2goi3b8ejbbxq.cloudfront.net, stack `SolarFixPreview`, last deployed 10:26 MYT.

## Summary
- Must items: 12 of 12 Met · Passes: Yes
- Should items: 7 of 7 Met
- Since the last review: 1 improved (S2: gateway answers now checked by the guardrail), 0 got worse
- Live checks for 14.30: S1, S2, S3 (mentors try the app); T4 is run by the team

## Top 5 fixes
1. **S2: Guardrail runs as DRAFT** (Must, effort S)
   - Problem: the app uses the working draft, so a console edit changes it at once.
   - Fix: publish a numbered guardrail version and pass that version in the code.
2. **S2: A failed gateway guardrail check lets the answer through** (Must, effort S)
   - Problem: if `ApplyGuardrail` itself errors, the gateway answer is kept; only a log line is written.
   - Fix: on a failed check, answer from Bedrock, which carries the guardrail.
3. **C1: Budget 60% used** (Must, effort S)
   - Problem: USD 12.06 of USD 20 is spent; the 50% alert has fired.
   - Fix: practise with text reports and the planner; use photo reports only for the demo.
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
| S1 | Must | Met | CloudFront https only; http:// returns 403 (second-stage-vs-finalised `pair-home.png`, 11:12) | - | same |
| S2 | Must | Met | Guardrail READY on every call; gateway questions and answers checked (`guardrail.py`) | Publish a version; fail closed | improved |
| S3 | Must | Met | Empty refused; 2,100 characters gives `text_too_long` (`s3-both.json`, 11:23) | - | same |
| S4 | Must | Met | `main` searched: no AWS keys, secrets or private keys | - | same |
| S5 | Should | Met | Role: own logs, table, guardrail; two models; gateway converse only | - | same |
| S6 | Should | Met | "Written by AI … may be wrong" under every answer; FAQ and legal pages | - | same |
| S7 | Should | Met | GitHub OIDC role, 1-hour sessions, removal 19 Dec in README | - | same |

## Stable
| ID | Level | Status | Evidence | Fix | Since last |
|---|---|---|---|---|---|
| T1 | Must | Met | Time limits; backups Haiku 5.5 → GPT-6 Luna → Haiku 4.5; busy message | - | same |
| T2 | Must | Met | Usage plans: 2 requests a second, 1,000 a day; forecast 5/10 | - | same |
| T3 | Must | Met | `main` at `aa96407`; revert and run Deploy, steps in README | - | same |
| T4 | Should | Met | After 10:26 deploy: 14 steps and 8 photos passed, 11:12–11:18 | Add photo language test | same |

## Cost-controlled
| ID | Level | Status | Evidence | Fix | Since last |
|---|---|---|---|---|---|
| C1 | Must | Met | Budget USD 20, alerts 50%, 75%, 100%, forecast; USD 12.06 spent | Keep practice to text reports | same |
| C2 | Must | Met | `maxTokens` on every call: 1,024 reports, 900 planner, gateway 3,000 | - | same |
| C3 | Must | Met | No EC2, NAT, databases or load balancers; DynamoDB on demand | - | same |
| C4 | Should | Met | `docs/model-choice.md`: Lab 2 table, model line, GPT-6 Luna backup | Add Haiku 5.5 to the test | same |
| C5 | Should | Met | 4 log groups keep 7 days; logs hold route, status, time only | - | same |

## Documented
| ID | Level | Status | Evidence | Fix | Since last |
|---|---|---|---|---|---|
| O1 | Must | Met | Two error alarms, both OK at 12:07; email subscription confirmed | - | same |
| O2 | Must | Met | README: what it does, diagram, go back, deploy steps 1–6 | - | same |
| O3 | Should | Met | Prompts in `bedrock.py`; Day 2 spec plus four change specs in `.kiro/specs/` | - | same |

## Unknown items: what to show us
- None. Evidence is in `docs/evidence/`, `docs/evidence/2026-12-17/` and `docs/evidence/2026-12-17/second-stage-vs-finalised/`.

## Questions for the team
- S2: should we publish a numbered guardrail version before the 16.30 lock?
- The 8 December stack `SolarFixVarick` is still running, with no guardrail or alarms. Delete it after judging?

## History
| Date | Commit | Must Met | Should Met |
|---|---|---|---|
| 17 Dec, 12:10 (after 10:26 deploy: guardrail answer check, GPT-6 Luna backup; checked read-only against this prompt by Claude Code) | aa96407 | 12/12 | 7/7 |
| 17 Dec, 08:30 (after final deploy, prompt-attack filter added) | 4ee1214 | 12/12 | 7/7 |
| 17 Dec, 07:40 (O3 prompts in one file, C4 Lab 2 run, 8 judge photos) | 83b9e30 | 12/12 | 7/7 |
| 17 Dec, 07:30 (T4 screenshots, Day 2 spec, model line) | d046a2d | 12/12 | 5/7 |
| 17 Dec, 01:31 (Day 2 improvement merged without its spec) | 99fff26 | 12/12 | 5/7 |
| 16 Dec, 22:58 (guardrail, alarms, budget, README added) | not recorded | 12/12 | 6/7 |
| 16 Dec, about 22:00 (first review, `docs/checklist-review-2026-12-16.md`) | not recorded | 8/12 | - |
