# Photo test: 8 judge photos (17 December 2026)

**Result: 8 of 8 PASS** on the live site https://d2goi3b8ejbbxq.cloudfront.net, after the final deploy at 08:15 MYT (checklist T4 and S2).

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
