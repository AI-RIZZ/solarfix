# Design: website updates since 8 December

## Pages

| Page | File | Job |
|---|---|---|
| Cover | `web/cover.html` | What SolarFix does, links to the three tools, FAQ, footer |
| Report | `web/index.html` | Report form, photos, result, report chat |
| Planner | `web/planner.html` | Energy planner (see `.kiro/specs/energy-planner/`) |
| System | `web/system.html` | How SolarFix is built and its limits |

Shared header, footer and storage notice live in `web/src/shell.ts`. All words come from `web/content/i18n/` (English, Malay; Iban drafts in `iba_todo.md` fall back to Malay).

## Photos

- The photo card in `web/src/app.ts` keeps a list of up to five prepared pictures. Each is resized in the browser before sending.
- `schemas/contracts.json`: `DiagnoseRequest` and `PhotoCheckRequest` take `photos` (1 to 5). The older `photo` field is still accepted for offline queues.
- The request size limit is 1.6 MB.
- The server sends each photo as its own image block.
- The Rainy days and Sparks examples attach two Wikimedia Commons photos, credited in `web/public/examples/CREDITS.md`. An example sent with its own unchanged pictures stays an example (checked by SHA-256).

## Messages

- A 429 maps to `service_busy`; an over-long field maps to `text_too_long`.
- The AI notice is a fixed line under the result and the chat.

## Legal and FAQ

- New i18n keys: `faq_*` and `footer_*`. The licence text is in `web/public/solarfix-license.txt` (MIT).

## Not changed

- The report's assessment rules, safety checks and model calls.
