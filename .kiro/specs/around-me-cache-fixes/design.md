# Design

`/area` already has an exact GET/HEAD behavior. Its custom cache policy currently forwards the area selectors, while `AreaRequestHeaders` forwards none. When switching to managed CachingDisabled, move the same three-name query whitelist to the existing origin request policy to preserve routing. `/diagnose` already uses CachingDisabled and sends no-store.

Use no-store in the Lambda response and on both client summary reads. Refresh after the opted-in `/area/report` write succeeds, so the refresh cannot race ahead of the write. Keep the tab, report and demo flows independent. The helper already uses fixed order and location preference. Add a regression test for property-order independence.

Put the build hash in the asset path because the CloudFront static cache policy ignores query strings. Static modules, styles and catalogs load from one build. The worker keeps a matching offline entry and tries the network first for the app page, scripts and styles. API requests bypass the worker.

The district picker supplies the code and display name. The form intercepts district identifiers before longhouse lookup. On startup, migrate old district identifiers saved as longhouses. Also recognize the hyphenated form the old normalizer produced for inputs such as `DS 528`.
