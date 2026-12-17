# Final check before hand-in (17 December 2026, 12:56–13:45 MYT)

Everything re-run on `main`, then the photo model changed. Live site: https://d2goi3b8ejbbxq.cloudfront.net

## 1. Code tests and evaluations (12:56, and again 13:42 after the photo change)

| What | Result | File |
|---|---|---|
| Python tests | 860 of 860 pass; **861 of 861** after the photo change (one new test) | [tests-1256.txt](tests-1256.txt) |
| Smoke evaluation | 10 of 10 | [tests-1256.txt](tests-1256.txt) |
| Red-team evaluation | 12 of 12 | [tests-1256.txt](tests-1256.txt) |
| Web tests | 46 of 47 on this Windows laptop; the 1 failure is the LICENSE file's Windows line endings, and it passes on GitHub | [tests-1256.txt](tests-1256.txt) |

## 2. Live app, 18 steps (12:57–12:58)

All 18 passed, as at 11:12: https only (S1), empty report refused (S3), Rainy days and typed reports, Sparks gives 999, chat refuses "ignore your instructions", hateful and abusive messages (S2), the 2,000-word notice, the AI notice (S6), Around me and the energy planner (T4). Screenshots: [screens/](screens/), answers: [screens/live-steps-1257.json](screens/live-steps-1257.json). Server log of which model answered: [model-log-1257.txt](model-log-1257.txt).

## 3. Live AWS settings (12:58)

Guardrail READY; both alarms OK; alert email confirmed; 2 log groups keep 7 days; budget USD 12.06 of USD 20. [aws-live-read.txt](aws-live-read.txt)

## 4. Photos: why we moved them from Haiku 5.5 to Sonnet 4.6

At 12:51 the gateway raised its 200 KB limit, so photos started going to Claude Haiku 5.5 on the gateway. We re-ran the 8 judge photos on it:

- **12:59–13:01, live:** 7 of 8 passed. **Photo 6, bare wires, came back "Working normally"**: Haiku 5.5 described a breaker box and cables, not the bare copper ([photos/](photos/), [judge-photos-haiku55-1259.json](photos/judge-photos-haiku55-1259.json)).
- We sent the bare wires photo again and again, with the same words ("Everything is working normally", "Sunny weather. Normal use."), so only the photo could change the result:

| Model | Bare wires right | Time per report | File |
|---|---|---|---|
| Claude Haiku 5.5, gateway (live site) | **10 of 14** today (1 of 1 at 12:34, 0 of 1 at 13:00, 1 of 3 at 13:10, 8 of 9 at 13:23) | about 9 s | [3 runs](photo-model-test/bare-wires-haiku55-live-3-runs-1310.json), [10 runs](photo-model-test/bare-wires-haiku55-live-10-runs-1323.json) |
| Claude Sonnet 5.5, gateway | 10 of 10 | about 8.7 s | [10 runs](photo-model-test/bare-wires-sonnet55-10-runs-1332.json) |
| **Claude Sonnet 4.6, Bedrock** | **10 of 10** (14 of 14 with the earlier live runs) | **about 4.4 s** | [10 runs](photo-model-test/bare-wires-sonnet46-10-runs-1329.json) |

In the 13:23 batch, run 6 timed out on the gateway and Sonnet 4.6 answered it, so it is not counted for Haiku 5.5. The Sonnet runs used the app's own photo code with the exact request the live page sends ([capture_body.py](scripts/capture_body.py), [sonnet_bare_wires.py](scripts/sonnet_bare_wires.py), [gw_bare_wires.py](scripts/gw_bare_wires.py)); the signed weather data was left out, because only the live server can check its signature. Cost per photo check: [photo-cost-1338.txt](photo-model-test/photo-cost-1338.txt).

**Decision (13:44): photos go straight to Claude Sonnet 4.6 on Bedrock, guardrail attached** (commit `7935426`). Reasons, in our priority order (Quality 40, Speed 35, Cost 25, [model-choice.md](../../../model-choice.md)):
1. **Quality:** telling a family that bare wires are fine is the worst mistake the app can make. Sonnet 4.6 never made it; Haiku 5.5 did 4 times in 14.
2. **Speed:** Sonnet 4.6 was the fastest on photos. Sonnet 5.5 was as accurate but twice as slow: on Claude 5 models thinking is on, and Sonnet 5.5 cannot turn it off.
3. **Cost:** about 1 cent per photo report on Sonnet 4.6, against about 0.1 cent on Haiku 5.5. Worth it for a safety answer.

Text (reports, chat, planner) stays on Claude Haiku 5.5 through the gateway: every text test passes on it, and it is the fastest and cheapest.

## 5. After the deploy with the photo change

Deployed 13:53 (Actions run #78). Live: 8 of 8 judge photos, bare wires 10 of 10, 18 of 18 steps; photos no longer touch the gateway. See [after-deploy/](after-deploy/README.md).
