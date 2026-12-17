# Second-stage app against the finalised app: evidence (17 December 2026)

The same steps were run on both live versions on 17 December 2026, 11:07 to 11:24 MYT:

- **Second-stage app (8 December 2026)**: the version we submitted at the second stage (commit `8a47c22`, also https://github.com/AI-RIZZ/AWSCopy), live at https://d3c0d0jjon7nmo.cloudfront.net (stack `SolarFixVarick`). Red bar in every screenshot.
- **Finalised app (17 December 2026)**: `main`, live at https://d2goi3b8ejbbxq.cloudfront.net (stack `SolarFixPreview`). Green bar in every screenshot.

The full write-up is `docs/submission/SolarFix-second-stage-vs-finalised-report.pdf` (and `.docx`).

| Folder | What is in it | Checklist |
|---|---|---|
| `screens/` | 14 screenshot pairs, second-stage on the left (`pair-*.png`), 2 planner shots (`only-*.png`), and the raw answers of both sites by step (`second-stage-log.json`, `finalised-log.json`) | S1, S2, S3, S6, T4 |
| `photos/` | The 8 judge photos on both sites, PASS or FAIL (`judge-pair-1.png` to `judge-pair-8.png`), and raw results (`second-stage-judge.json`, `finalised-judge.json`). Second-stage 5 of 8, finalised 8 of 8 | S2, T4 |
| `aws-and-repo/` | Live AWS settings of both stacks (`Varick.txt` = second-stage, `Preview.txt` = finalised), the budget (`budget.txt`), the same code checks on both commits (`repo-second-stage.txt`, `repo-finalised.txt`), and the empty and over-long input test (`s3-both.json`) | S2, S3, S4, S5, T2, C1, C2, C5, O1, O2, O3 |
| `scripts/` | The scripts that took the screenshots and ran the tests, so the comparison can be repeated | — |

Notes:
- Inside the scripts and the raw `.json` logs, `before` means the second-stage app and `after` means the finalised app. The logs are kept exactly as recorded.
- The version name in each screenshot's bottom bar was re-lettered after capture with `scripts/relabel_bars.py` (from "BEFORE · 8 Dec version" / "AFTER · 17 Dec version"). The step, web address and time in each bar are unchanged from the capture.
- Account IDs are not shown.
