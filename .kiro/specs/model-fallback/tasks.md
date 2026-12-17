# Tasks: models and fallback

- [x] 1. 5.5 models: no temperature, reasoning off (`8865107`, 16 Dec 14:29) (requirement 9)
- [x] 2. Photos get their own model setting, Sonnet 4.6 (`367f9fe`, 16 Dec 15:57) (requirement 6)
- [x] 3. Text reports and photos through the gateway, Bedrock fallback, 429 pause (`84e07c7`, 16 Dec 16:17) (requirements 1, 3–6)
- [x] 4. Around me sentence, planner and district lookup through the gateway (`c28a5aa`, `71d52c3`, 16 Dec 16:24 and 16:35) (requirement 1)
- [x] 5. Chat through the gateway with tools written into the prompt (`94df2d8`, 16 Dec 16:45) (requirement 1)
- [x] 6. Guardrail on Bedrock calls; resident's words checked before the gateway (`a5b8da3`, 16 Dec 22:19) (requirement 7)
- [x] 7. Fallback log gives kind, size and reason, never the text (`077102e`, 16 Dec 19:51) (requirement 10)
- [x] 8. Prompt-attack filter on the guardrail (`4ee1214`, 17 Dec 08:02)
- [x] 9. Guardrail checks gateway answers; `gpt-6-luna` backup; photos fall back to Sonnet 4.6, then Haiku 4.5 (`bf752c0`, 17 Dec 10:09) (requirements 2, 6, 7)
- [x] 10. Tests: `tests/test_gateway.py`, `tests/test_guardrail.py`
- [x] 11. Live check, 17 December 08:16–08:24: 39 text answers by `haiku-5.5`, 7 photo reports on Bedrock, 0 fallbacks to Haiku 4.5 (`docs/evidence/2026-12-17/model-log-after-final-deploy.txt`)
- [x] 12. `gpt-6-luna` chosen as the backup from the 17 December gateway tests: same price per token as Haiku 5.5, fastest on every input (`docs/model-choice.md`)
