# After the photo-model deploy (17 December 2026, 13:53–14:00 MYT)

Commit `7935426` (photos to Claude Sonnet 4.6 on Bedrock) was deployed by GitHub Actions run #78, finished 13:53 MYT, with photo analysis on. Then, on the live site https://d2goi3b8ejbbxq.cloudfront.net:

| Test | Result | File |
|---|---|---|
| 8 judge photos, same words as before | **8 of 8 PASS** (13:53–13:55): photos 1–3 Working normally; 4, 5, 6 Technician needed; 7 Technician needed + 999; 8 cat set aside. 3.0 to 8.6 s | [photos/](photos/), [judge-photos-sonnet46-1353.json](photos/judge-photos-sonnet46-1353.json) |
| Bare wires, 10 times | **10 of 10 Technician needed** (13:55–13:58), 4.3 to 5.0 s | [bare-wires-sonnet46-live-10-runs-1356.json](bare-wires-sonnet46-live-10-runs-1356.json) |
| The 18 live steps (S1, S2, S3, S6, T4, planner) | **18 of 18**, the same answers as at 12:57 | [screens/](screens/), [live-steps-1358.json](screens/live-steps-1358.json) |
| Which model answered | Text: `gateway_reply model=haiku-5.5` (23). Photos: no gateway line at all, so every photo went to Bedrock (Sonnet 4.6) | [model-log-1353.txt](model-log-1353.txt) |

So on the live app, bare wires is now right 10 of 10, where Haiku 5.5 was right 10 of 14.
