# SolarFix rain forecast tasks

- [x] Locate the current diagnosis, rendering and storage code. Verify the provider contracts and draft the specification.
- [x] Obtain owner approval to implement AI-assisted place search.
- [x] Add `config/districts.json` with verified IDs for 45 Sarawak districts and vetted aliases. Package both forecast configuration files with the Lambda. Implement exact lookup, AI-assisted place resolution, district confirmation, the forecast route, cache and calculations.
- [x] Add the place search, three-day card and outcome B Energy Check note. Add English and Bahasa Malaysia strings, with Bahasa Malaysia fallbacks marked for review in the Iban locale. Give safety results precedence over forecast and energy display.
- [x] Test place lookup, forecast calculations, fallback, expiry and safety handling with recorded or synthetic responses.
- [ ] **Blocked on owner input.** Confirm verified district coordinates and the 4.5-hour normal-sun baseline. Decide whether to allow GPS with a revised notice or resolve it to a district on the phone. Verify official MET warning coverage and decide how fresh the official warning line must be before enabling it.
- [ ] Present the implementation diff and test results for review. Obtain separate approval before deploying.
- [ ] **Blocked on owner input.** Confirm how the SARES limiter and daily reset work. Leave the diagnosis prompt unchanged for evening cutoffs until then.
