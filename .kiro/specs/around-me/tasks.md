# Around me implementation and acceptance

- [x] Inventory the current location, device identity, diagnosis and DynamoDB paths. Document the proposed design, IAM delta, prompt changes and cost.
- [ ] Get the owner's approval of the spec, proposed IAM scopes and prompt diff before editing application code.
- [x] Add normalized area validation, the known-code registry, confirmation, and consent contracts. Preserve existing report, photo and safety paths. Make the village field optional.
- [x] Add DynamoDB items, signed publication grants, a separate Area API/Lambda, route-scoped permissions, aggregate privacy, cache and per-IP controls. Validate the SAM template locally.
- [x] Add hash tabs, opt-in, area setup, share/copy/print QR, localized cards and clearly isolated demo mode. Add English, Bahasa Malaysia and Iban strings with `_review: true` for Iban.
- [x] Add post-assessment neighbour context, keeping optional calls off the initial diagnosis path. Validate it with recorded model replies and fixed categories.
- [x] Run local feature, regression and safety tests and gather the four requested local screenshots. Local results include 79 Python tests, 27 web tests, 10 smoke scenarios, and 12 red-team scenarios. CloudFormation lint and the SAM translation check passed, including the three exact API Gateway permissions.
- [ ] Ask for separate deployment approval. Before releasing, review the actual IAM/template diff, selected model, live photo-analysis flag and logging settings. Publish only on approval and verify the deployed site.

## Test matrix

| Area | Acceptance check | Status |
| --- | --- | --- |
| Consent and payload | Start unchecked on a fresh browser. Remember the user's choice and show it. Opt-out writes zero events. Opt-in emits only approved keys and classifications, with a seven-day TTL. Verify absence of text, photos, exact GPS, phone numbers, raw nonce and case tokens in the area table/API and logs. | Planned |
| Deduplication | Submit twice from one device for the same partition/category/day, including concurrent requests. Verify one item and one home. Test before and after Asia/Kuching midnight, repeated categories across days, three partitions, and recovery from partial writes. | Planned |
| Windows and privacy | Two unique phones suppress totals and category counts. Three reveal them. A single danger report shows the unconfirmed warning and rounded time. Verify 24-hour and seven-day boundary cases, expired rows pending TTL, incomplete queries, no area identifiers in output, and cache expiry at threshold boundaries. | Planned |
| GPS | Denial, timeout and unavailable location leave code and district usable. Verify the three Geolocation API options and that a previously saved 2-dp cell still works once location is off. Check precise coordinates stay outside storage and requests. | Planned |
| Codes and sharing | `la-ugat `, `LA UGAT`, and `LA-UGAT` map to the same demo test key. `LA-UAGT` suggests `LA-UGAT` in a synthetic registry. Yes confirms and No preserves the typed code as unlisted. Two known codes one letter apart remain distinct. Unknown and ambiguous cases show no suggestion. The link asks before saving. WhatsApp, copy, and the printed QR encode the same app link. | Planned |
| Area selection | With both code and cell, read the code for the longhouse card and the district separately. Observe each eligible partition on an opted-in write. District-only shows the location prompt. No area and no typed village still allow diagnosis without area publication. | Planned |
| Page and demo | Check the keyboard tab pattern, history, focus, mobile layout, language switching, status announcements and accessible warnings. Live and striped demo output never mix. Demo use makes no read, write or model request for Around me. | Planned |
| Neighbour evidence | Three distinct other devices in the same category in the last 24 hours produce exactly one anonymized line and a suitable explanation addendum. Two others plus the reporting device, different category, district-only, and expired events send no line. Test refusal, malformed model output and a stale result arriving after another assessment. | Planned |
| Safety and failures | Preserve immediate Sparks safety, sticky C and live image mode. Verify no Area call delays the initial result. Simulate lookup/write failure, throttle, loss of connection, background/closed app, tampered and expired grants, duplicate receipts, and completed clarification. Replayed offline reports still submit with no area metadata. | Planned |
| Infrastructure | Inspect translated route permissions, validate the cache and per-IP rule, check logging settings and verify no area credentials reach the browser. Use mocked services before approval and live verification only after deployment approval. | Planned |

## Screenshots after implementation

Capture the following from a local preview with fictional data. Include desktop and mobile layouts where they show a material difference.

1. Demo off with the live-mode cards fed by a local fixture and the data attribution visible.
2. Demo on with striped banners on every demo card and the danger warning.
3. GPS-denied fallback with the code field and district picker visible.
4. The **Did you mean** prompt for a mistyped fictional longhouse code, before confirmation.
