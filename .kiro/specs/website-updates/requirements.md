# Requirements: website updates since 8 December

Note: this spec was written on 17 December 2026, after the changes were built and deployed. It records the plan and the rules the website now follows. Commits: `9a608bb`, `f7446f0`, `077102e`, `bf752c0` (16 and 17 December).

## One-page plan

- **Problem:** the 8 December website was one long page. A family could attach only one photo, a busy service looked like a broken report, the page did not say that answers come from AI, and there was no privacy policy, licence or disclaimer.
- **User:** a resident of a SARES longhouse in Sarawak on a phone, for example a father reporting that the lights go off every night.
- **What will change:** separate cover, report, planner and system pages; up to five photos per report; clear busy and too-long messages; an AI notice; an FAQ on privacy and AI; and legal pages linked from every page.
- **How we will show it:** open the cover page, go to the report, drop two photos, send it, and point to the AI notice under the result; then open the footer's privacy policy.
- **Done when:** the checks below pass, and the three typical uses (Rainy days report, Sparks report, Around me) still work.

## Requirements (EARS)

1. THE SYSTEM SHALL have separate pages for the cover, the report form, the energy planner and the system description.
2. WHEN a resident adds photos to a report, THE SYSTEM SHALL accept from one to five pictures, show a preview of each with its own remove button, and show how many are ready ("2 of 5 photos ready").
3. WHEN a resident adds a sixth photo or a file that is not a picture, THE SYSTEM SHALL refuse it and say why.
4. WHEN a report is sent with photos, THE SYSTEM SHALL send every photo to the AI as its own image.
5. WHEN a report queued offline holds the older single photo, THE SYSTEM SHALL still accept it.
6. WHEN the daily request limit is reached (HTTP 429), THE SYSTEM SHALL say SolarFix is busy, not ask the resident to check the report.
7. WHEN a message is longer than its limit, THE SYSTEM SHALL say it is too long.
8. WHEN the report is empty, THE SYSTEM SHALL ask for the details in the browser without sending a request.
9. THE SYSTEM SHALL show an AI notice under every result and under the chat (checklist S6).
10. THE SYSTEM SHALL answer privacy, data handling and AI questions in the FAQ, with the AI notice first.
11. THE SYSTEM SHALL link the privacy policy, disclaimer, licence and credits from the footer of every page, with the copyright line.
12. THE SYSTEM SHALL show a storage notice until the resident closes it once, and SHALL store nothing optional.
13. THE SYSTEM SHALL give every button a tap target of at least 44 px.
