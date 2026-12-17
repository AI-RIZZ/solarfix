# Tasks: energy planner and forecasting chat

- [x] 1. Planner page, appliance list, allowance and weather forecaster (`9a608bb`, 16 Dec 14:15) (requirements 1–4)
- [x] 2. Planner reads intent through the CendekiAwan gateway with the schema in the prompt, Bedrock as fallback (`71d52c3`, 16 Dec 16:35) (requirement 5)
- [x] 3. Mission 01: planner safety and engineering corrections (`86b4929`, 16 Dec 21:13)
- [x] 4. Mission 02: intent and conversation state; follow-up questions; current estimate without changes (`9405365`, `65300f8`, 16 Dec 21:28 and 22:55) (requirements 6, 8)
- [x] 5. Reservations with numbers and zero durations read before the model (`52cd339`, `24ee474`, 16 Dec 23:26) (requirement 7)
- [x] 6. Mission 05: size, language, length and unsafe-content checks (`8f651b4`, `b7de776`, `99fff26`, 17 Dec 00:41–01:05) (requirements 9–11)
- [x] 7. Offline reader answers when no model does; one retry on the refusal model within 8 s (`bf752c0`, 17 Dec 10:09) (requirement 12)
- [x] 8. Report chat runs the same checks (`8229d87`, `04bb3f4`, 17 Dec 09:21 and 09:28) (requirements 13, 14)
- [x] 9. Tests: `tests/test_planner_dialogue.py`, `tests/test_energy_plan.py`, `tests/test_request_validation.py`, `tests/test_chat_wishes.py`, `web/tests/planner-energy.test.mjs`
- [x] 10. Live check after the 09:25 deploy: "kill urself" and four "2000 word" messages on a Rainy days and a Sparks report (`docs/evidence/2026-12-17/live-chat-checks-after-fix.json`)
- [ ] 11. Native Iban speaker checks the planner notices
