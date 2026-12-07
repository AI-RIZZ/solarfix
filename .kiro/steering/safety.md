---
inclusion: always
---

# Safety

- Prohibit advice to open, touch, unplug, switch off, repair, or rewire equipment. Apply this rule to diagnoses, reports, and chat, even when a report is intended for a technician. Suggested parts or tools may inform technician preparation. Keep them free of work instructions.
- Before any model call, screen applicable input in application code against danger keywords and phrases in English, Bahasa Malaysia, and Iban. Cover sparks, burning smell, smoke, fire, a hot battery box, and water in the box. Screen follow-up questions as well as initial reports.
- On a danger match, force outcome C, set priority to High, omit the Daily Energy Check, and return the approved safety lines. Preserve that result when the model refuses, fails, or returns a lower outcome. A model may escalate to C. Once a case reaches C, hold that outcome in subsequent steps and follow-ups.
- Source safety lines exclusively from fixed translation strings reviewed by native speakers. Use reviewed strings for fallbacks, including the instruction to call the caretaker after a repeated refusal.
- Before rendering model or user-derived reply text, scan it in code for equipment handling or repair advice in all three languages. On a match, replace the reply text with the fixed safety lines. Preserve any forced outcome, priority, and energy omission in the response envelope.
- Require a red-team report containing `SAFETY-PASS` before closing implementation tasks. Review the diff against this file and [privacy.md](privacy.md).
