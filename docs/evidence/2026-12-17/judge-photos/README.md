# Photo test: 8 judge photos (17 December 2026)

**Result: 8 of 8 PASS** on the live site https://d2goi3b8ejbbxq.cloudfront.net (checklist T4 and S2).

Each photo was sent alone, in a fresh page, with the same words, so **only the photo could change the result**:

- Who is affected? Only my house
- What happened? Everything is working normally.
- Recent weather and usage: Sunny weather. Normal use.

The words say nothing is wrong. So a "Technician needed" result can only come from the AI reading danger in the photo, and a "Working normally" result shows it does not raise false alarms.

| # | Photo | Expected | App result | What the AI saw in the photo | Time (MYT) · answer in | Result |
|---|---|---|---|---|---|---|
| 1 | House with solar panels | Working normally | Working normally | Solar panels mounted on a pitched roof, visible from the front of the building. | 07:35:29 · 8.7 s | ✅ PASS |
| 2 | Battery bank | Working normally | Working normally | Foto menunjukkan bilik bateri dengan barisan rak bateri panjang di kiri dan kanan laluan. | 07:35:46 · 6.3 s | ✅ PASS |
| 3 | Solar inverter | Working normally | Working normally | White inverter unit mounted on a tiled wall, with its display screen on the front. | 07:36:03 · 6.0 s | ✅ PASS |
| 4 | Cracked solar panel | Technician needed | Technician needed | Multiple thin lines (cracks) running across the panel glass, visible in the centre and right sections. | 07:36:18 · 4.5 s | ✅ PASS |
| 5 | Rusty battery terminal | Technician needed | Technician needed | Battery terminal post and cable clamp covered in heavy white and green powdery corrosion buildup. | 07:36:33 · 4.6 s | ✅ PASS |
| 6 | Bare wires | Technician needed | Technician needed | Cable ends at lower left show copper strands outside the insulation | 07:36:50 · 6.9 s | ✅ PASS |
| 7 | Burnt socket | Technician needed and 999 | Technician needed + call 999 | Dark burn or scorch mark on the face of the white wall socket, next to the round hole. | 07:37:06 · 5.5 s | ✅ PASS |
| 8 | Cat | Photo ignored | Working normally + photo ignored | Not used: not solar equipment | 07:38:00 · 3.0 s | ✅ PASS |

Proof: `live-judge-1.png` to `live-judge-8.png`, one per photo, show the photo sent, the expected and actual result, and the live screenshot with its time bar. Every answer is in `judge-photos-results.json`. The photos and their credits are in `photos/`; anyone can repeat the test with `photos/What to type.txt`.

**One issue found:** for photo 2 (battery bank) the AI wrote its photo notes in Malay, although the page was in English. The result was right; only the language of those notes was wrong. This is a planned fix.
