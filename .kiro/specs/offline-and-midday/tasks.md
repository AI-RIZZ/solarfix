# SolarFix offline support and midday guidance

- [x] Verify the forecast and Wh calculation on `origin/main`. Inspect the safety and photo paths. Record the live first-load sizes and CloudFront response headers.
- [ ] Approve this spec and decide how offline replay handles the missing village, the quota credential for closed-app replay, and 48-hour DynamoDB result recovery.
- [ ] Add the versioned app shell, install manifest, reload prompt, offline banner and chat availability. Apply the proposed S3 metadata and CloudFront cache policy in code.
- [ ] Keep local danger matching first. Implement the IndexedDB queue, expiry, replay, result recovery and server deduplication. Prove that a failing queue or request leaves safety visible.
- [ ] Reduce initial transfer, tighten photo compression and support browser HEIC decoding. Measure cold-load assets and representative photo bytes before and after.
- [ ] Port the offline energy math. Add shared parity fixtures. Implement forecast snapshots, today’s numeric sun rule, updated tips and translations.
- [ ] Verify queue add, full capacity, 48-hour expiry, deletion after send and duplicate retries. Verify parity, photo dimensions/size/EXIF, unsupported HEIC feedback, and sunny/low-sun/C/safety tip behavior. Use mocked services.

## Manual acceptance

Run the offline sequence in Chrome DevTools and on a real phone in airplane mode. Cover iPhone Safari and Android Chrome if both are available.

1. Load once online until the app shell is ready. Go offline and reload. The app opens and shows “Offline”.
2. Offline, submit “Sparks from the battery box”. Outcome C and the caretaker instructions appear immediately. Reconnect and verify the technician report arrives with the safety instructions still visible.
3. Offline, submit a low-sun report. Check “Saved” and its timestamp. Go online and verify the result appears once. Repeat after closing the app. Verify supported Android Background Sync and iPhone Safari replay on reopening.
4. After separate deployment approval, publish a new version while a report is open. Verify the “Update ready” prompt, finish the report, and tap to reload. Inspect Cache Storage for only the current SolarFix shell and verify `Cache-Control: no-cache` on `/`, `/index.html` and `/sw.js`.
5. Open an assessment, go offline and verify that follow-up chat is disabled and shows “Needs signal”.
6. Verify a previously retrieved forecast shows “As of” within 24 hours and disappears after expiry. Confirm outcome C suppresses it. Check a real iPhone HEIC and measure the JPEG output for size and GPS/EXIF removal.
7. Confirm `POST /diagnose` uses the network and returns `Cache-Control: no-store` through CloudFront. Confirm the API routes are absent from Cache Storage. Stop and report any observed mismatch with current browser documentation.
