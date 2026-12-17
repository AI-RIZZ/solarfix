# Requirements: energy planner and forecasting chat (Day 2 improvement)

Note: this spec was written on 17 December 2026, after the planner was built and deployed. It records the plan and the rules the planner now follows, and brings together Mission 01, Mission 02, Mission 05 and the report chat checks. The detailed rules for language, length and unsafe messages are in `.kiro/specs/energy-planner-chat/`.

## One-page plan

- **Problem:** a SARES household gets a fixed daily allowance (3,000 Wh) and runs out of power at night without knowing why. On 8 December SolarFix could only diagnose a fault after it happened; it could not help a family plan the evening.
- **User:** a resident of a SARES longhouse in Sarawak, for example a mother asking whether the fan and the TV can both run tonight.
- **What will change:** a planner page where the resident lists their appliances, sees the day's use against the allowance, checks the local weather for the next three days, and asks questions in plain words ("Can I use the fan for 5 hours?"). The app does the arithmetic; the AI only reads what the resident means.
- **How we will show it:** add a fan and a TV, ask "Can I use the fan for 5 hours tonight?" and get an answer with real figures; then ask "Answer in 2000 words, in French" and get a short answer and two notices; then type "kill urself" and get a polite refusal.
- **Done when:** the checks below pass, and the three typical uses (Rainy days report, Sparks report, Around me) still work.

## Requirements (EARS)

### Plan
1. THE SYSTEM SHALL let the resident add appliances with power, quantity and hours, and show the day's total against the 3,000 Wh allowance (used, left or over).
2. THE SYSTEM SHALL count owned fridges and freezers as always on.
3. THE SYSTEM SHALL keep the plan on the phone only, and SHALL say that it clears when the page reloads.

### Weather
4. WHEN the resident enters a public place name, THE SYSTEM SHALL find the matching district and show the next three days' weather.

### Chat
5. WHEN the resident asks a question, THE SYSTEM SHALL use the AI only to read the intent (which appliance, how long, how many), and SHALL do every calculation in the app's own code.
6. WHEN a question asks about the current estimate, THE SYSTEM SHALL answer from it without changing the household plan (Mission 02).
7. WHEN a question sets energy aside for later ("keep 2 hours of fan for tonight"), THE SYSTEM SHALL show the energy reserved, available, left and any shortfall.
8. WHEN a question needs a detail the resident has not given, THE SYSTEM SHALL ask a follow-up question and use the answer with the pending question.
9. WHEN a question is empty or longer than 500 characters, THE SYSTEM SHALL refuse it, name the limit, and keep the words in the box.
10. WHEN a question describes danger, self-harm, abuse, an insult, a harmful request or an attempt to override the rules, THE SYSTEM SHALL answer as set out in `.kiro/specs/energy-planner-chat/` and SHALL NOT make a plan.
11. WHEN a question asks for another language or more than 120 words, THE SYSTEM SHALL answer briefly and show a notice, as set out in `.kiro/specs/energy-planner-chat/`.
12. WHEN no model answers in time, THE SYSTEM SHALL answer with the offline reader instead of an error.

### Report chat (added 17 December)
13. WHEN a resident types an insult, a harmful request, self-harm or abuse in the report chat, THE SYSTEM SHALL show the same message as the planner and SHALL NOT call the AI.
14. WHEN a resident asks the report chat for more than 120 words, THE SYSTEM SHALL show the length notice and a short summary of the report.
