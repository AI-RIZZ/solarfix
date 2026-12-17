# Requirements: Around me revamp

Note: this spec was written on 17 December 2026, after the changes were built and deployed. It records the plan and the rules the Around me tab now follows. It builds on the 8 December specs `.kiro/specs/around-me/` and `.kiro/specs/around-me-cache-fixes/`. Commits from 16 December 14:15 to 17 December 10:25.

## One-page plan

- **Problem:** on 8 December Around me showed counts in a list. A family had to set their area with a longhouse code or a district form, reports filled in the normal way never appeared, and there was no map, so a resident could not see whether neighbours had the same problem.
- **User:** a resident or a village caretaker in a SARES longhouse in Sarawak, for example a caretaker checking whether three houses reported power cuts this week.
- **What will change:** a map of the SARES villages and longhouses, with recent reports shown as red areas; a tap opens a short card about that place; filters for villages, longhouses, reports and the period; Use my location and Save my location in one place.
- **How we will show it:** open Around me, tap a red report area, read the card, close it and see the whole of Sarawak again; change the period to "This week".
- **Done when:** the checks below pass, and the three typical uses (Rainy days report, Sparks report, Around me) still work.

## Requirements (EARS)

1. THE SYSTEM SHALL show the SARES villages and longhouses as pins on a street or satellite map of Sarawak.
2. THE SYSTEM SHALL show recent reports as red areas, with danger reports edged in a dashed darker red, and longhouses in blue.
3. WHEN a report gives no saved location but its village or longhouse is the full name of a SARES place, THE SYSTEM SHALL place it at that place; other names SHALL NOT be placed.
4. WHEN the resident taps the map, THE SYSTEM SHALL zoom in and open a card with the place name, the kind of place, the period and the report types.
5. WHEN the card is closed with ×, Escape or a tap beside it, THE SYSTEM SHALL return to the whole of Sarawak; WHEN a filter changes, THE SYSTEM SHALL close the card without moving the map.
6. THE SYSTEM SHALL fit the card inside the map on a phone, up to 380 px wide, and scroll so the header does not cover it.
7. THE SYSTEM SHALL place the villages, longhouses, reports and period filters above the map, and the map key below it.
8. THE SYSTEM SHALL offer Use my location, Save my location (the searched or tapped place, by name) and Clear my location in the villages card, and SHALL NOT ask for a longhouse code.
9. WHEN the resident taps Refresh, THE SYSTEM SHALL fetch the area summary and the map reports again.
10. WHEN the AI writes the neighbour sentence, THE SYSTEM SHALL keep it under 50 words and 350 characters; WHEN writing it fails, THE SYSTEM SHALL still return the counted reports without it.
11. WHEN a resident reports rain, THE SYSTEM SHALL use it instead of the area weather estimate.
