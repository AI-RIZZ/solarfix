# Design: energy planner chat checks

Each check is separate and returns a code. The page turns codes into words, so two wishes give two notices without a rule for the pair.

| Part | Job |
|---|---|
| `src/solarfix/request_format.py` | Finds language and length wishes, takes them out of the question, returns notices |
| `src/solarfix/content_safety.py` | Tells a disclosure, a harmful request and an electrical hazard apart |
| `src/solarfix/plan_service.py` | Runs the checks in the order below |
| `noticeCopy` in `web/src/results.ts` | Words for each code, in each language |

## Order

| # | Check | Result |
|---|---|---|
| 1 | Blank, or over 500 characters | Refused whole, limit named (requirement 1) |
| 2 | Electrical danger or injury | Hazard advice (requirement 2) |
| 3 | Self-harm, abuse, harmful request, insult, override | Support message or short refusal, no model call (requirements 3 and 4) |
| 4 | Language asked for | This answer only (requirements 5 and 6) |
| 5 | Length asked for | Notice over 120 words (requirement 7) |
| 6 | Scope and intent | Unrelated questions get the usual answer |
| 7 | Energy calculation | Unchanged; never sees the wishes (requirement 8) |
| 8 | Wording | Notices, result and units in the answer's language |

Unchanged: the infrastructure, the Bedrock Guardrail and the models. Messages that the word patterns miss still meet the model and the guardrail.
