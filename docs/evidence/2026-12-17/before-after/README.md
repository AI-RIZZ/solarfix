# Before and after evidence (17 December 2026)

The same steps were run on both live versions on 17 December 2026, 11:07 to 11:24 MYT:

- **BEFORE**: the 8 December version (commit `8a47c22`, also https://github.com/AI-RIZZ/AWSCopy), live at https://d3c0d0jjon7nmo.cloudfront.net (stack `SolarFixVarick`). Red bar in every screenshot.
- **AFTER**: the final version (`main`), live at https://d2goi3b8ejbbxq.cloudfront.net (stack `SolarFixPreview`). Green bar in every screenshot.

The full write-up is `docs/submission/SolarFix-before-after-report.pdf` (and `.docx`).

| Folder | What is in it | Checklist |
|---|---|---|
| `screens/` | 14 before/after screenshot pairs (`pair-*.png`), 2 planner shots (`only-*.png`), and the raw answers of both sites by step (`before-log.json`, `after-log.json`) | S1, S2, S3, S6, T4 |
| `photos/` | The 8 judge photos on both sites, PASS or FAIL (`ba-judge-1.png` to `ba-judge-8.png`), and raw results (`before-judge.json`, `after-judge.json`). BEFORE 5 of 8, AFTER 8 of 8 | S2, T4 |
| `aws-and-repo/` | Live AWS settings of both stacks (`Varick.txt`, `Preview.txt`), the budget (`budget.txt`), the same code checks on both commits (`repo-before.txt`, `repo-after.txt`), and the empty and over-long input test (`s3-both.json`) | S2, S3, S4, S5, T2, C1, C2, C5, O1, O2, O3 |
| `scripts/` | The scripts that took the screenshots and ran the tests, so the comparison can be repeated | — |

Account IDs are not shown.
