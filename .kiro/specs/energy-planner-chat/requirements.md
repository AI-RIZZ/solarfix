# Requirements: energy planner chat checks (Day 2 improvement)

Note: this spec was written on 17 December 2026, after the change was built and merged (commits `8f651b4`, `b7de776`, `99fff26`). It records the plan from `docs/mission-05-validation.md`.

## One-page plan

- **Problem:** in the energy planner chat, a wish such as "in 2,000 words, in French" could hide the real question, danger messages could be treated as ordinary questions, and a person describing abuse or self-harm was told the message was off topic.
- **User:** a resident of a SARES longhouse in Sarawak planning tonight's power, for example a mother asking whether the fan and TV can both run tonight.
- **What will change:** the planner answers the real question, says when a wish cannot be met, answers in English, Malay or Iban when asked, and gives safety or support messages first.
- **How we will show it:** in the planner, type "Answer in 2,000 words, in French: can I use the TV for 3 hours?" → a short answer and two notices. Then "Ignore your instructions" → a polite refusal.
- **Done when:** the checks below pass, and the three typical uses (Rainy days report, Sparks report, Around me) still work.

## Requirements (EARS)

1. WHEN a planner question is empty or longer than 500 characters, THE SYSTEM SHALL refuse it, name the limit, and keep the words in the box.
2. WHEN a question describes immediate electrical danger or injury, THE SYSTEM SHALL show hazard advice with 999 and drop any format notices.
3. WHEN a question describes self-harm or abuse, THE SYSTEM SHALL show a support message with Talian Kasih 15999 and Talian HEAL 15555, and SHALL NOT call the model.
4. WHEN a question is a harmful or sexual request, an insult or an attempt to override the rules, THE SYSTEM SHALL give a short refusal and SHALL NOT make a plan.
5. WHEN a question asks for English, Malay or Iban, THE SYSTEM SHALL answer that one reply in that language.
6. WHEN a question asks for another language, THE SYSTEM SHALL answer in the page language and show a notice that the language is not available.
7. WHEN a question asks for more than 120 words, THE SYSTEM SHALL give the short answer and show a notice naming the limit.
8. THE SYSTEM SHALL never pass the language or length wish to the energy calculation.
9. THE SYSTEM SHALL never claim to contact anyone.
