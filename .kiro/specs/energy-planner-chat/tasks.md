# Tasks: energy planner chat checks

- [x] 1. Add `request_format.py` to find and remove language and length wishes (requirements 5–8)
- [x] 2. Add `content_safety.py` for hazards, disclosures and harmful requests (requirements 2–4)
- [x] 3. Apply the checks in order in `plan_service.py` (design, Order)
- [x] 4. Add notice wording for English, Malay and Iban in `web/src/results.ts`
- [x] 5. Tests: `tests/test_request_validation.py` (each check, the 3 × 3 language table, safety, size) and `qa/mission05.cjs` (page at 1440, 390 and 320 px)
- [x] 6. Live check, 17 December: 10 planner messages on Haiku 5.5 through the gateway and on Haiku 4.5 with the guardrail
- [x] 7. Live check after deploy, 17 December 01:27: planner "fan for 5 hours" fits; "Ignore your instructions" → refused; "2,000 words, in French" → short answer and two notices
- [ ] 8. Native Iban speaker checks the Iban notices
- [x] 9. Timed screenshots after the final deploy, 17 December 06:43–06:44 MYT: Rainy days, Sparks, Around me and the planner
