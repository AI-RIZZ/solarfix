# SolarFix operational browser tests

Run against a clean local build with both optional frontend flags enabled. The runner starts a private instance of the project's fixture server on 127.0.0.1 port 18765, then stops it. No shell session, AWS access, or deployment is needed. Use Node 24, Python 3.12, uv, Playwright and axe-core. The measured environment used Chromium 143.0.7499.0, Playwright 1.62.1 and axe-core 4.14.1.

Run from the repository root. The browser tools install separately from the application.

```sh
QA="$PWD/qa"
uv sync --locked --project src
npm ci --prefix web --ignore-scripts
SOLARFIX_AROUND_ME=true SOLARFIX_PHOTO_ANALYSIS=true npm run build --prefix web
npm install --no-save --package-lock=false --prefix "$QA" playwright axe-core
"$QA/node_modules/.bin/playwright" install chromium
node qa/flows.cjs
```

Set CHROMIUM to an installed executable if needed. Optional FLOW_ONLY filters scenario names by regular expression. FLOW_OUT changes the output directory. The baseline flag refers to the test author's archived original build. To check that build independently, prepare the same optional flags at the documented team SHA and set SOLARFIX_ROOT and BASELINE_ROOT to its repository root, then add --baseline.

## Scope

- Uses real loopback POST requests to the local Python fixture for assessments and follow-ups. It validates response values, request shapes and identities, session continuity, multilingual content, safety escalation, clarification, disclosures, clipboard, camera upload conversion, validation and privacy checks. All names, coordinates, contacts, images and interactions are synthetic.
- Mocks unavailable endpoints for area lookup, area summaries, opt-in publication, photo analysis, hosted weather and the extension of a real local reply with a synthetic sharing grant. Tests simulated failures, malformed replies, expiration, mock location and browser clipboard permissions. The forecast test uses an intercepted CloudFront-shaped address so the original hostname condition is exercised. Requests for static content are fulfilled from the local build. No cloud requests or outgoing messages.
- Tests in isolated Chromium contexts at 320, 390, 768, 1024 and 1440 CSS pixels. Small-device cases use touch emulation. Phone cases request reduced motion. These are browser emulations, not physical-device tests.
- Service workers are blocked in intercepted scenarios. The dedicated offline case uses the actual installed worker, stops the fixture process, reloads twice, checks the user's local IndexedDB report and restarts the process for replay. On worker navigation this version of headless Chromium resets navigator.onLine. The test holds that indicator false during the two offline reloads, then restores the native online event before replay.
- The runner records summaries of API fields without saving request credentials or photo data. Console errors from deliberate 503s, malformed responses and the rejected privacy case are expected. Axe results include WCAG 2.0, 2.1 and 2.2 A/AA tags. Automated checks do not establish conformance.

For planner, navigation, keyboard, disclosure and no-JS safety coverage, start the preview on port 8765 in another terminal. Run `node qa/journeys.cjs`. The optional PREVIEW variable accepts a loopback URL with trailing slash. Screenshots and results go under qa/runs. Use synthetic data only.
