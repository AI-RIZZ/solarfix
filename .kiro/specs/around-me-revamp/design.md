# Design: Around me revamp

## Files

| Part | File |
|---|---|
| Map, pins, report areas, card | `web/src/area-map.ts`, `web/workspace.css` |
| Location buttons and filters | `web/src/around-me.ts`, `web/src/around-me-location.ts` |
| Area summary and map reports | `src/solarfix/area_lambda.py` (`/area/map` route), `src/solarfix/around_me.py` |
| Village and longhouse places | `web/content/area-places.json` |

## Map

- Street and satellite tiles, with a "Whole Sarawak" button on the map.
- Pins: longhouses blue. Report areas: red circles; danger reports have a dashed darker red edge. The key below the map says so.
- A tap zooms in, then opens the card. The card holds the place name, a short kind line, one period line and the report types, in 14 px text.

## Placing reports

A report counts on the map from its saved location. Without one, a village or longhouse name that exactly matches a SARES place in `area-places.json` uses that place. No other text is guessed.

## Neighbour sentence

Written through the CendekiAwan gateway, with Bedrock as the fallback (see `.kiro/specs/model-fallback/`). The prompt asks for under 30 words; the app accepts up to 50 words and 350 characters. A failed sentence leaves the counts complete.

## Not changed

- How reports are counted, stored (DynamoDB, with expiry) and kept anonymous, as set out in `.kiro/specs/around-me/`.
