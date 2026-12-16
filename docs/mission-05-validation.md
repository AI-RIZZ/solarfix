# Mission 05: input validation, response language and content safety

## What was wrong

- A wish such as "in 2,000 words, in French" stayed inside the question. It could hide the question from the planner's own grammar, and nobody was told that the wish could not be met.
- Language followed the page only. A resident could not ask for one answer in another supported language.
- Electric shock, explosion and damaged cable messages could be treated as ordinary or unrelated planner questions.
- A person describing abuse or self-harm was told the message was off topic. Guardrail filters in the template are built for English, French and Spanish, so Malay and Iban need a check in the app.
- A planner message stopped by the guardrail looked like an outage (503).
- The chat and report boxes cut a long paste at 2,000 characters without saying so.
- Chat showed "unavailable" when the model now and then skipped the JSON format.

## How it works now

Each check is separate and returns a code. The page turns codes into words, so two wishes give two notices without a rule for the pair.

| Part | Job |
| --- | --- |
| `src/solarfix/request_format.py` | Finds language and length wishes, takes them out of the question, returns notices |
| `src/solarfix/content_safety.py` | Tells a disclosure, a harmful request and an electrical hazard apart |
| `plan_service.py`, `app.py` | Apply the order below in the planner and in Ask SolarFix |
| `noticeCopy` in `web/src/results.ts` | Localised wording for a code |

### Order

| # | Check | Result |
| --- | --- | --- |
| 1 | Blank, or over 500 (planner) / 2,000 (chat, report) characters | Refused whole, limit named, words kept in the box |
| 2 | Immediate electrical danger or injury | Hazard advice. Format notices are dropped. Support lines are added if the person also describes abuse or self-harm |
| 3 | Self-harm, abuse, harmful or sexual request, insult, override attempt | Support message or short refusal. No model call, no plan |
| 4 | Language asked for | English, Malay or Iban is used for this answer only. Any other language gives a notice |
| 5 | Length asked for | Over 120 words gives a notice |
| 6 | Scope and intent | Unrelated questions get the usual answer |
| 7 | Energy calculation | Unchanged. It never sees the wishes |
| 8 | Wording | Notices, result, units and labels in the answer's language |

Notices from 4 and 5 add up. Steps 1 to 3 stop the message. The language the question is written in does not choose the answer's language: the page language does, unless another supported one is asked for.

### Why 120 words

A chat answer is written as 2 or 3 short sentences and the contract allows at most 800 characters, about 120 words. A request above that can never be met. Pages, paragraphs, lines and sentences are converted to words first. Wh, kWh, W and hours are never read as a length.

### Languages

| Page | Asked: English | Asked: Malay | Asked: Iban | Asked: other |
| --- | --- | --- | --- | --- |
| English | English | Malay | Iban* | English + notice |
| Malay | English | Malay | Iban* | Malay + notice |
| Iban | English | Malay | Iban* | Iban* + notice |

\* Iban is incomplete. Missing words are shown in Malay with a note that says so. Chat replies that come back mainly in Malay get the same note.

## Emergency numbers

999, Talian Kasih 15999 (24 hours) and Talian HEAL 15555 (8 am to midnight), checked on 17 December 2026 at
[malaysia.gov.my](https://www.malaysia.gov.my/en/topics/talian-kasih-15999) and [Malay Mail](https://www.malaymail.com/news/malaysia/2026/01/06/about-80-malaysians-a-day-turn-to-heal-15555-mental-health-hotline-for-help-says-health-minister/204492).
The app never claims to contact anyone.

## Tests

Run offline with fixtures or mocks unless marked live.

- `tests/test_request_validation.py`: each check alone and together, the 3 × 3 language matrix, safety, size, timing
- `evals/cases/red-team.jsonl`: six new cases
- `qa/mission05.cjs`: what the page shows at 1440, 390 and 320 px, with accessibility scans
- Live, 17 December 2026: Haiku 5.5 through the gateway, and Haiku 4.5 on Bedrock with the guardrail. See the pull request for what was seen

`qa/journeys.cjs` and 7 checks in `qa/flows.cjs` also fail on main before this change. They expect older pages.

## Limits

- Word patterns cannot catch every phrase. Messages they miss still meet the model and the guardrail.
- No native Iban speaker has checked the Iban drafts in `iba_todo.md`. They are not used. Safety messages are in Malay on the Iban page.
- The Iban reply check counts common words, so a mixed reply can be labelled wrongly.
- Infrastructure, the guardrail and the models are unchanged. A stricter guardrail is worth testing later, but the same words describe electrical injuries.
