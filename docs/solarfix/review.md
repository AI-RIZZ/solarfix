# SolarFix V2 · review and local preview

The new front page gives households direct routes to a report, a daily plan and safety. A pair of original illustrated scenes places the service beside a Sarawak river. The day and night diagram lets a reader choose the array, inverter, battery or longhouse and see where power comes from. It is an illustration, with no telemetry. Instrument Serif, DM Sans, a warm paper surface and dark green ink carry into the tools. All essential resources are local.

[Source and references](checkpoints.md) · [Design brief](design-brief.md) · [Research](research.md) · [Interaction plan](interaction-plan.md) · [30 techniques and fallbacks](techniques.md) · [Preservation matrix](preservation.md) · [Browser test method](../../qa/flows-readme.md)

## Run locally

Use Node 24, Python 3.12 and uv in the repository root. The local Python server supplies fixture replies. No AWS credentials or deployment are required.

```sh
uv sync --locked --project src
npm ci --prefix web --ignore-scripts
npm run build --prefix web
uv run --locked --project src python -m solarfix.local
```

Open [the local preview](http://127.0.0.1:8765/). Use **Report a problem**, choose **Rainy days** and submit. Expect outcome B, 1,630 Wh and 54.3% in the v2 fixture. Try **Sparks** for the urgent path. The archived team README previously gave 2,030 Wh for rain. Both builds returned the same 1,630 Wh. Stop with Ctrl+C.

The default build deliberately gates Around me and photo analysis. For isolated browser checks use the optional build and the linked browser test method. The hosted forecast depends on its original hostname gate. Rebuild without flags to restore defaults. Keep the preview on loopback. No merge, workflow dispatch, cloud resources or infrastructure commands are part of preview.

## Verification

```sh
uv run --locked --project src python -m pytest tests
npm test --prefix web
uv run --locked --project src python -m evals.run
uv run --locked --project src python -m evals.run --suite red-team
```

- Baseline and redesign passed 136 Python tests, 32 Node tests, 10 smoke and 12 safety cases. The production build includes tsc. No separate lint script exists.
- Local Chromium 143 ran 94 operational checks across 12 scenarios, plus planning, deep links, keyboard, reduced motion, persistence and no-JavaScript safety checks. A separate default-build run verified gates, navigation, rain and sparks. The optional build exercised 320, 390, 768, 1024 and 1440 px layouts. The final screen sweep had no horizontal overflow or unexpected console errors. Across the sweep, operations and journeys, 31 + 24 + 16 axe scans reported zero violations. This is automated evidence, not accessibility certification.
- Real loopback requests exercised /diagnose and /chat on fixtures. The offline test stopped the server, reloaded twice under the installed worker with the browser offline indicator pinned, then replayed from IndexedDB after reconnect. Optional photo, hosted forecast, location and area services used controlled responses. Expected rejection and network failures were intentionally injected. No Bedrock, hosted AWS, real caretaker sends or device-camera tests. Physical iOS, Android, Safari, Firefox and native-speaker review remain unverified. New Iban gaps follow the team's Bahasa Malaysia and English fallback and are listed in web/content/i18n/iba_todo.md.
- Lighthouse mobile simulation, default loopback landing page, final run scored performance 90, accessibility 100, best practices 100 and SEO 100. FCP 2.4 s, LCP 3.3 s, TBT 0 ms, CLS 0 and transfer 530 KiB. Repeat runs fluctuated. LCP still exceeds the 2.5 s target. These are lab results.
- Team main was checked against GitHub at 8a47c22a316101f7595f7e6c7ba63308b5400cb8. Local commits descend from that object. The authorised personal import replaces the whole tree independently of ancestry. Engine, offline calculations, contracts, guardrails, server, infrastructure and deployment rules were left intact.

## Evidence and critique

Evidence paths are relative to SolarFix-Evidence.zip. Compare qa/before/1440-top.png and qa/final/1440-top.png, then repeat at 390. Compare the original form with qa/final/390-report.png. The new landing page separates discovery from the working form while #report bypasses the cover. See qa/final/1440-system.png, qa/final/1440-night.png, qa/motion/wipe.jpg and qa/motion/log.json for interactive states. See qa/flows and qa/journeys for errors, over-budget cases, urgent messages and offline recovery.

1. First complete render exposed an unnamed exploration link, wrapped scene captions, crowded planner totals and excessive portrait spacing. Fixed naming, mobile tables and sizing. Re-rendered the full sweep.
2. Reviewed the second render in colour and grayscale, checked the focal silhouette and five-second reading order, then refined the tablet rhythm, crop, contrast and image loading. The river, raised house and illustrated power paths still identify this product with the name hidden. The primary action and safety remain reachable before scrolling.
3. Operational testing identified two baseline accessibility issues involving the QR control and keyboard access to the chat region. Corrected both. The urgent follow-up began 584 px above the visible area in the baseline test. It now starts 146 px inside the viewport. Tightened the translated header, replaced weather emoji, removed transient low contrast from the planner entrance and verified native scroll movement and the evening wipe frame by frame.

| Independent internal assessment | Score | Remaining limitations |
| --- | ---: | --- |
| Art direction | 19/20 | Operational pages use less of the place-specific imagery |
| Composition | 14/15 | Dense report and follow-up states |
| Typography | 9/10 | Narrow translated layouts limit line breaks |
| Interaction | 13/15 | The strongest storytelling is concentrated in the exhibit |
| Assets | 9/10 | Small crops lose some landscape detail |
| Usability | 13/15 | At the narrowest widths the safety shortcut relies on its labelled shield icon |
| Engineering | 13/15 | Mobile loading headroom and limited cross-engine evidence |
| **Total** | **90/100** | No unresolved major defect identified in the reviewed states |

The score is an internal judgement. The final small fixes did not receive an additional independent score.
