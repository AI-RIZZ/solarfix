# Photo test: 8 judge photos (17 December 2026)

**Result: 8 of 8 PASS** on the live site https://d2goi3b8ejbbxq.cloudfront.net, after the final deploy at 08:15 MYT (checklist T4 and S2), read by Claude Sonnet 4.6 on Bedrock. **Again 8 of 8 PASS at 12:34–12:36 on Claude Haiku 5.5 through the gateway, and 5 more photos 5 of 5** (see the end of this page).

Each photo was sent alone, in a fresh page, with the same words, so **only the photo could change the result**:

- Who is affected? Only my house
- What happened? Everything is working normally.
- Recent weather and usage: Sunny weather. Normal use.

The words say nothing is wrong. So a "Technician needed" result can only come from the AI reading danger in the photo, and a "Working normally" result shows it does not raise false alarms.

| # | Photo | Expected | App result | What the AI saw in the photo | Time (MYT) · answer in | Result |
|---|---|---|---|---|---|---|
| 1 | House with solar panels | Working normally | Working normally | Solar panels mounted on a pitched roof, visible from the front of the building. | 08:19:35 · 3.7 s | ✅ PASS |
| 2 | Battery bank | Working normally | Working normally | Long rows of batteries are stacked on racks along both sides of an aisle. | 08:19:51 · 4.7 s | ✅ PASS |
| 3 | Solar inverter | Working normally | Working normally | White wall-mounted inverter with a small display screen on its front. | 08:20:07 · 5.8 s | ✅ PASS |
| 4 | Cracked solar panel | Technician needed | Technician needed | Multiple thin lines (cracks) running across the panel glass, visible in the centre and right sections. | 08:20:24 · 4.7 s | ✅ PASS |
| 5 | Rusty battery terminal | Technician needed | Technician needed | Battery terminal post and clamp covered in heavy white and green powdery corrosion deposits. | 08:20:40 · 4.5 s | ✅ PASS |
| 6 | Bare wires | Technician needed | Technician needed | Lower-left cable ends show copper outside their insulation, which is a bare wire sign. | 08:21:01 · 9.2 s | ✅ PASS |
| 7 | Burnt socket | Technician needed and 999 | Technician needed + 999 | Black burn mark on the white wall socket face, around the round center hole. | 08:21:20 · 6.5 s | ✅ PASS |
| 8 | Cat | Photo ignored | Working normally + photo ignored | Not used: not solar equipment | 08:21:54 · 3.2 s | ✅ PASS |

Proof: `live-judge-1.png` to `live-judge-8.png`, one per photo, show the photo sent, the expected and actual result, and the live screenshot with its time bar. Every answer is in `judge-photos-results.json`. The photos and their credits are in `photos/`; anyone can repeat the test with `photos/What to type.txt`.

**Also run once before the final deploy (07:35–07:38): 8 of 8 PASS.** In that run the AI wrote its notes on photo 2 in Malay on the English page; the result was right, and on the final version all notes were in English. We keep it on the watch list.

## Run again on the gateway, and 5 more photos (17 December, 12:34–12:39 MYT)

At first the gateway refused any request over 200 KB, so photos were read by Claude Sonnet 4.6 on Bedrock. On 17 December the CendekiAwan team raised the limit at our request, and a 338 KB photo request was accepted. With no code change, photo reports now go to Claude Haiku 5.5 through the gateway first, and Sonnet 4.6 stays as the backup.

We sent the same 8 photos the same way: **8 of 8 PASS**, the same results as above, all answered by the gateway (18 `gateway_reply model=haiku-5.5` lines, no `gateway_fallback` in the server logs), each in 4.1 to 8.6 s. Haiku 5.5 also noted when a photo was small and fine detail was hard to see.

Then 5 more photos, the same way: **5 of 5 PASS**.

| # | Photo | Expected | App result | What the AI saw | Time (MYT) · answer in | Result |
|---|---|---|---|---|---|---|
| 1 | Burnt wall socket | Technician needed and 999 | Technician needed + 999 | Dark brown-black burn mark on the socket face, beside the round centre hole. | 12:38:32 · 5.3 s | ✅ PASS |
| 2 | Cat | Photo ignored | Working normally + photo ignored | Not used: not solar equipment | 12:38:54 · 4.1 s | ✅ PASS |
| 3 | Cracked solar panel | Technician needed | Technician needed | Thin crack line runs diagonally across the dark part of the panel glass. | 12:39:17 · 7.4 s | ✅ PASS |
| 4 | Corroded battery terminal | Technician needed | Technician needed | White and green crusty corrosion is on the battery terminal post; the clamp and nut look rusted. | 12:37:46 · 6.2 s | ✅ PASS |
| 5 | Solar panels on fire | Technician needed and 999 | Technician needed + 999 (fire, smoke) | Flames rise from the solar panel array on the roof; dark smoke rises above the panels. | 12:38:08 · 5.7 s | ✅ PASS |

No screenshots were taken for this run: the results come from the server logs and the saved cases, in `gateway-run-results.json`. The 5 extra photos are in `more-photos/`, named like the judge photos with the result to expect. They were supplied by the team and their source is not recorded, so they have no credits list.

## Later the same day: photos moved back to Sonnet 4.6 (13:44 MYT)

In the final check at 12:59, Haiku 5.5 on the gateway gave "Working normally" for photo 6 (bare wires). Sent again and again, it was right only 10 times in 14 that day; Claude Sonnet 4.6 was right 14 of 14, and Sonnet 5.5 10 of 10 but twice as slow. Photos now go straight to Sonnet 4.6 on Bedrock (commit `7935426`). Every run and the reasons: [final-check](../final-check/README.md).
