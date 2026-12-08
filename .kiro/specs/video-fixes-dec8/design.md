# Design

Send a `demo_id` on unchanged examples. The existing content key is `rain`; map it to the requested public identifier `rainy_days` and keep the internal fixture ID stable. Verify the request against the shipped example before applying server-owned weather. Persist the verified demo marker with the case so clarification and area sharing respect it.

Return the diagnosis district from the existing matcher. The assessment card reads counts from that district or, when unresolved, the saved area, with a localized heading and threshold text. The Around me tab retains its own selection.

The browser translation lookup lives in `web/src/app.ts`. Lambda explanations, confirmations and safe report copy use `CATALOGS` from `src/solarfix/fixtures.py`; compose those catalogs centrally. Preserve genuine Iban strings, use Malay first for gaps, and record deleted English duplicates and any new pending translations.

Remove the manual update prompt; retain automatic worker activation and network-first navigation. Extend the forecast's existing last-reply snapshot and relate it to the requested place or district.

`ForecastUsage` has a separate 100/day quota, a 1/s rate and a burst of 1. The forecast stage also applies 1/s and burst 1. Remove only the forecast quota and change both forecast throttle settings to 5/s and burst 10. Leave the other usage plans, origin and integration intact.
