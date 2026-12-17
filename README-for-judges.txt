SolarFix - Team AI-RIZZ - AWS CendekiAwan 2026
Where to find everything for judging (updated 17 December 2026)
=====================================================================

WHAT IT IS
SolarFix helps families in off-grid SARES solar longhouses in Sarawak when
their power goes wrong. A resident describes the problem (and can add photos);
SolarFix says whether it is normal, low sun / too much use, or needs a
technician, works out the energy use, and writes a report for the caretaker.

---------------------------------------------------------------------
1. TRY THE APP
---------------------------------------------------------------------
Live app (finalised, 17 Dec):  https://d2goi3b8ejbbxq.cloudfront.net
  - Report tab: tap "Rainy days" or "Sparks" for a ready example, or type
    your own. Try nonsense ("asdfgh") to see the input check.
  - Ask SolarFix: follow-up chat after an assessment.
  - Energy planner: "Can I use the fan for 5 hours?"
  - Around me: map of SARES villages and nearby reports.
Second-stage app (8 Dec, for comparison):  https://d3c0d0jjon7nmo.cloudfront.net

---------------------------------------------------------------------
2. START HERE: THE CHECKLIST REVIEW (the hand-in)
---------------------------------------------------------------------
https://github.com/AI-RIZZ/solarfix/blob/main/docs/wa-review.md
  Must 12 of 12 Met, Should 7 of 7 Met. Every row links to its evidence.

---------------------------------------------------------------------
3. THE REPORT
---------------------------------------------------------------------
https://github.com/AI-RIZZ/solarfix/blob/main/docs/submission/SolarFix-second-stage-vs-finalised-report.pdf
  55 pages. Why SolarFix stands out, all three labs, the checklist before and
  after, side-by-side screenshots of both apps, our reasoning for each change,
  the 8 judge photos, the judging criteria, and what is still open.
  (37 MB: if GitHub shows "View raw", click it to download.)

---------------------------------------------------------------------
4. LAB FILES
---------------------------------------------------------------------
Lab 1 - prompt tests:   https://github.com/AI-RIZZ/solarfix/blob/main/docs/prompt-tests.md
        prompt before:  https://github.com/AI-RIZZ/solarfix/blob/main/docs/prompt-before.md
Lab 2 - model choice:   https://github.com/AI-RIZZ/solarfix/blob/main/docs/model-choice.md
Lab 3 - checklist:      https://github.com/AI-RIZZ/solarfix/blob/main/docs/wa-review.md
README (diagram, "go back" steps, how to run and deploy):
                        https://github.com/AI-RIZZ/solarfix/blob/main/README.md
Kiro specs (17), agents, hooks, steering:
                        https://github.com/AI-RIZZ/solarfix/tree/main/.kiro

---------------------------------------------------------------------
5. EVIDENCE (screenshots, test results, live AWS reads)
---------------------------------------------------------------------
All evidence:  https://github.com/AI-RIZZ/solarfix/tree/main/docs/evidence/2026-12-17
  final-check/               all tests re-run, live steps, photo-model test
                             (why photos use Claude Sonnet 4.6), AWS settings
  second-stage-vs-finalised/ the same steps on both apps, with screenshots
  judge-photos/              the 8 judge photos: 8 of 8 right
  input-check-and-district/           input check and weather district, live checks

---------------------------------------------------------------------
6. KEY FACTS
---------------------------------------------------------------------
Models:  text - Claude Haiku 5.5 (CendekiAwan gateway), GPT-6 Luna backup,
         Claude Haiku 4.5 on Amazon Bedrock as fallback;
         photos - Claude Sonnet 4.6 on Bedrock (bare wires right 24 of 24;
         Haiku 5.5 missed it 4 times in 14).
AWS:     Bedrock + Guardrails, Lambda, API Gateway, CloudFront, S3,
         DynamoDB, CloudWatch alarms, AWS Budgets. Region ap-southeast-5.
Tests:   1,458 Python tests, 51 web tests, smoke 10/10, red-team 12/12.
Cost:    USD 12.06 of the USD 20 budget this month, all pay-per-use.
Code:    https://github.com/AI-RIZZ/solarfix
