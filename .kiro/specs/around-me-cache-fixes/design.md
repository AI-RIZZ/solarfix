# Design

`/area` already has an exact GET/HEAD behavior. Its custom cache policy currently forwards the area selectors, while `AreaRequestHeaders` forwards none. When switching to managed CachingDisabled, move the same three-name query whitelist to the existing origin request policy to preserve routing. `/diagnose` already uses CachingDisabled and sends no-store.

Use no-store in the Lambda response and on both client summary reads. Refresh after the opted-in `/area/report` write succeeds, so the refresh cannot race ahead of the write. Keep the tab, report and demo flows independent. The helper already uses fixed order and location preference. Add a regression test for property-order independence.

For the remaining work, bind the build hash to the offline entry point and static asset URLs, then verify cache transitions and offline fallback. Resolve district aliases against the existing picker options and repair invalid saved longhouse identifiers before creating a share URL.
