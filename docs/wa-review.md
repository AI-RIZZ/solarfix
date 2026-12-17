# Well-Architected review: AI-RIZZ, SolarFix

Date: 17 December 2026, 08:30 MYT · Commit: 4ee1214 · Account: team sandbox (ID not shown) · Region: ap-southeast-5

SolarFix helps families in off-grid SARES solar homes in Sarawak when their power goes wrong. Models: Claude Haiku 5.5 through the CendekiAwan gateway; on Bedrock `global.anthropic.claude-haiku-4-5-20251001-v1:0`, and `global.anthropic.claude-sonnet-4-6` for photos. Live app: https://d2goi3b8ejbbxq.cloudfront.net, stack `SolarFixPreview`, last deployed 08:15 MYT.

## Summary
- Must items: 12 of 12 Met · Passes: Yes
- Should items: 7 of 7 Met
- Since the last review: 1 improved (S2: prompt-attack filter now on), 0 got worse
- Live checks for 14.30: S1, S2, S3 (mentors try the app); T4 is run by the team

## Top 5 fixes
1. **C1: Half the budget is used** (Must, effort S)
   - Problem: USD 11.76 of USD 20 is spent, and the 50% alert has fired.
   - Fix: practise with text reports and the planner; use photo reports only for the demo.
2. **S2: Gateway answers skip the guardrail** (Must, effort M)
   - Problem: on the CendekiAwan gateway, only the resident's words are checked, not the answer.
   - Fix: also run `ApplyGuardrail` with `source="OUTPUT"` on gateway answers.
3. **S2: Guardrail runs as DRAFT** (Must, effort S)
   - Problem: the app uses the working draft, so a console edit changes it at once.
   - Fix: publish a numbered guardrail version and pass that version in the code.
4. **C4: Haiku 5.5 not in the model test** (Should, effort S)
   - Problem: the playground has no Haiku 5.5, so Haiku 4.5 stood in for it.
   - Fix: re-run the five Lab 2 inputs on Haiku 5.5 through the gateway when possible.
5. **T4: Photo notes once in the wrong language** (Should, effort S)
   - Problem: before the final deploy, notes on one photo came out in Malay on the English page.
   - Fix: add a test that photo notes follow the page language.

Also needed to pass: none

## Safe
| ID | Level | Status | Evidence | Fix | Since last |
|---|---|---|---|---|---|
| S1 | Must | Met | CloudFront https only; http:// returns 403 (`live-s1-*.png`, 08:18) | - | same |
| S2 | Must | Met | Guardrail `sv1c95oh1oou`: 5 content filters plus prompt attack, every call | Check gateway answers too; publish a version | improved |
| S3 | Must | Met | Empty report refused; chat over 2,000, planner over 500 characters refused | - | same |
| S4 | Must | Met | 248 files and full history searched: no keys or passwords | - | same |
| S5 | Should | Met | Role `SolarFixRuntime`: two models, own guardrail, own table, own logs | - | same |
| S6 | Should | Met | "Written by AI … may be wrong" under every answer | - | same |
| S7 | Should | Met | GitHub OIDC role, 1-hour sessions, removal 19 Dec in README | - | same |

## Stable
| ID | Level | Status | Evidence | Fix | Since last |
|---|---|---|---|---|---|
| T1 | Must | Met | Time limits: gateway 10 s, Bedrock 8 s, page 25 s; friendly messages | - | same |
| T2 | Must | Met | API Gateway usage plans: 2 requests a second, 1,000 a day | - | same |
| T3 | Must | Met | `main` at `4ee1214`; revert and run Deploy, steps in README | - | same |
| T4 | Should | Met | After 08:15 deploy: 4 typical uses and 8 photos passed, 08:18–08:22 | Watch photo note language | same |

## Cost-controlled
| ID | Level | Status | Evidence | Fix | Since last |
|---|---|---|---|---|---|
| C1 | Must | Met | Budget USD 20, alerts 50%, 75%, 100%; USD 11.76 spent | Keep practice to text reports | same |
| C2 | Must | Met | `maxTokens` on every call: 1,024 reports, 900 planner | - | same |
| C3 | Must | Met | No EC2, NAT, databases or load balancers; DynamoDB on demand | - | same |
| C4 | Should | Met | `docs/model-choice.md`: Lab 2 table; live logs show Haiku 5.5 answering | Re-test on Haiku 5.5 | same |
| C5 | Should | Met | 4 log groups keep 7 days; logs hold route, status, time only | - | same |

## Documented
| ID | Level | Status | Evidence | Fix | Since last |
|---|---|---|---|---|---|
| O1 | Must | Met | Two error alarms, OK; email subscription confirmed | - | same |
| O2 | Must | Met | README: what it does, diagram, go back, deploy steps 1–6 | - | same |
| O3 | Should | Met | Prompts in `src/solarfix/bedrock.py`; spec `.kiro/specs/energy-planner-chat/` | - | same |

## Unknown items: what to show us
- None. Evidence is in `docs/evidence/` and `docs/evidence/2026-12-17/`.

## Questions for the team
- S2: should we publish a numbered guardrail version before the 16.30 lock?

## History
| Date | Commit | Must Met | Should Met |
|---|---|---|---|
| 17 Dec, 08:30 (after final deploy, prompt-attack filter added) | 4ee1214 | 12/12 | 7/7 |
| 17 Dec, 07:40 (O3 prompts in one file, C4 Lab 2 run, 8 judge photos) | 83b9e30 | 12/12 | 7/7 |
| 17 Dec, 07:30 (T4 screenshots, Day 2 spec, model line) | d046a2d | 12/12 | 5/7 |
| 17 Dec, 01:31 (Day 2 improvement merged without its spec) | 99fff26 | 12/12 | 5/7 |
| 16 Dec, 22:58 (guardrail, alarms, budget, README added) | not recorded | 12/12 | 6/7 |
| 16 Dec, about 22:00 (first review, `docs/checklist-review-2026-12-16.md`) | not recorded | 8/12 | - |
