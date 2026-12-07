# SolarFix offline support and midday guidance

## Current state

- `origin/main` contains the forecast spec and “Next 3 days” implementation, `config/appliance_defaults.json`, and the Python Wh calculator. Today’s numeric solar data is absent because the district coordinates are unset. Qualitative rain guidance can use the existing MET forecast.
- On submit, `web/src/app.ts` calls the matcher in `safety.js` using the phrases in `content/safety.json`. A hit renders the local outcome C and reveals the safety messages before `/diagnose`. The request still runs for the technician report. If it fails, the local safety result stays on screen.
- The browser accepts JPEG, PNG and WebP up to 16 MiB. It decodes, draws on a canvas at up to 1280 px, tries several JPEG qualities, and retries at 900 px if needed. It caps the encoded photo at 512 KiB before sending it as base64. Canvas re-encoding omits the original EXIF. HEIC currently fails the type check.
- The live CloudFront cold-load asset bodies total **317,945 bytes transferred** and **367,604 bytes decoded**. `longhouse.webp` accounts for **294,028 bytes** transferred. All measured assets return `Cache-Control: no-cache`. An empty `POST /diagnose` returned HTTP 400 with `Cache-Control: no-store`. The SAM template sets `CachingDisabled` on all three API paths. [CloudFront managed cache policies](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/using-managed-cache-policies.html)

## App shell and data use

- Pre-cache HTML, CSS, JS, icons, hero WebP, all three translation files, safety and demo catalogs, district names, and the shared appliance defaults. Use a deployment-unique cache name, cache-first reads on the static allowlist and network-only API requests. Delete older SolarFix shell caches on activation. Activate a waiting worker on the user’s tap and reload that tab once. Keep the prompt available while the user finishes the report. Combine browser connectivity events with network failures. [Service worker activation](https://developer.mozilla.org/en-US/docs/Web/API/ServiceWorkerGlobalScope/skipWaiting) · [Browser online status](https://developer.mozilla.org/en-US/docs/Web/API/Navigator/onLine)
- Set a **180 KiB cold-load transfer budget**, including the first service worker install and unique pre-cache downloads, against the current 310.5 KiB page load. Target a hero WebP under 125 KiB, load photo code only when needed by the page, and reuse browser downloads during installation where possible. Measure the initial page and pre-cache traffic on a fresh profile. Measure photo blobs separately from their base64 upload sizes.
- After approval, replace the existing `aws s3 sync` line in `Publish the website` with these commands. Write the service worker version during the build using the workflow run ID and attempt. Keep the existing CloudFront invalidation after upload. Set the default CloudFront policy’s minimum TTL to zero so it honours `no-cache` for `/`, `/index.html` and `/sw.js`.

```bash
aws s3 sync web/dist/ "s3://$site_bucket/" --exclude index.html --exclude sw.js --cache-control no-cache --only-show-errors
aws s3 cp web/dist/index.html "s3://$site_bucket/index.html" --content-type text/html --cache-control no-cache --only-show-errors
aws s3 cp web/dist/sw.js "s3://$site_bucket/sw.js" --content-type application/javascript --cache-control no-cache --only-show-errors
```

- Reuse the canvas pipeline with JPEG output under 200,000 bytes for successful uploads. Keep a compressed blob in IndexedDB and base64-encode just before sending. Try native HEIC/HEIF decoding, including file-picker MIME variations, and show a localized JPEG conversion message if the browser cannot decode it. [WebKit HEIC support](https://webkit.org/blog/14445/webkit-features-in-safari-17-0/)

## Safety, replay and privacy

- Render local safety synchronously before any queue, photo or network work. An offline submit then tries to save separately. A queue error or stale response cannot replace the safety result. Use the existing validation and safety checks when sending to Lambda.
- Store pending forms in IndexedDB. Apply the five-item limit and expiry in transactions. Share a short send claim across open tabs and the worker, and reuse the original request ID on every attempt. On success delete the form and keep only the per-request receipt needed to recover an unseen result. Show recovered results without overwriting an active report.
- **DynamoDB is needed for durable 48-hour deduplication.** Reuse the existing cases table and its current `GetItem`, `PutItem` and `UpdateItem` permissions. Use conditional writes for an in-progress claim and one completed result per request. Put the 48-hour deadline on the record and enforce it on reads. Bind receipt recovery to the original sender or an unguessable per-report credential. Keep the minimum redacted result needed for recovery, with no photo or raw request body. Recovered assessments do not extend the current chat session lifetime.
- **Approval decision.** `/diagnose` currently requires a village for routine reports. Keep it out of IndexedDB. To send automatically, allow the offline replay path to accept an omitted village and leave the technician’s location field blank. To keep village mandatory, ask the user to re-enter it after reconnecting before sending. A closed Chromium worker also cannot read the page’s existing quota nonce from `localStorage`. For fully automatic closed-app replay, approve a worker-usable same-origin credential for the existing quota separately from the queue. Until that choice is made, use the existing quota when the page is open. iPhone Safari flushes on reopen and foreground reconnect. [Background Sync browser support](https://caniuse.com/background-sync)

## Energy and forecast

- Use explicitly selected appliances, optional user overrides and the shared defaults for the offline estimate. Match Python’s decimal arithmetic, duty-cycle rules, unknown values, allowance comparison and half-up percentage rounding. Use the same set of about ten fixtures in both test suites.
- Keep only a normalized forecast display snapshot and fetch time in app storage. Reuse a snapshot only for the matching public forecast district. Exclude the household location, search text and coordinates. Expire it after 24 hours and refresh when a connection returns. Keep it out of the service worker response cache.
- Add a separate optional today value to the forecast contract using the Malaysia calendar date, with the three-day series unchanged. Gate the sunny tip on a same-day numeric value meeting `normal_sun_hours`. Gate the wet-weather tip on the existing low-sun warning and keep the tonight limit when calculated. Reuse the existing Energy Check tip slot. Suppress all of them for outcome C or `safety`. The numeric tip and numeric tonight limit require verified district coordinates and available solar readings.
