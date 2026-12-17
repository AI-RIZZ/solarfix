# Design: energy planner and forecasting chat

## Pages and files

| Part | File | Job |
|---|---|---|
| Page | `web/planner.html`, `web/src/planner.ts`, `web/src/forecaster.ts` | Appliance list, totals, weather, chat |
| Offline reader | `web/src/energy-offline.ts` | Reads simple questions without a model |
| Service | `src/solarfix/plan_service.py` | Checks, intent reading, answers |
| Household maths | `src/solarfix/planning.py`, `src/solarfix/energy.py` | Scenarios, reservations, totals; no model input is trusted |
| Conversation | `src/solarfix/conversation.py` | Follow-up questions and context (Mission 02) |
| Checks | `src/solarfix/request_format.py`, `src/solarfix/content_safety.py` | Language, length and unsafe content (Mission 05) |
| Prompt | `src/solarfix/bedrock.py` (`PLANNER_SYSTEM`, `PLANNER_JSON_REPLY`) | Every system prompt in one file |

## Order for each question

1. Size and empty checks (500 characters).
2. `content_safety.review`: danger first, then self-harm and abuse support, then refusals.
3. `read_wishes`: language and length wishes are taken out and become notices.
4. Local grammar for clear questions (numbers, durations, reservations).
5. Otherwise the model reads the intent as JSON (the CendekiAwan gateway first, Bedrock as the fallback; see `.kiro/specs/model-fallback/`).
6. The app computes the answer from the household plan. The model writes no figures.

## Report chat

`PreviewApp._chat` in `src/solarfix/app.py` runs steps 2 and 3 before the chat model. A content code returns its message key with no model call. A length wish returns `notice_requested_length`; with nothing else asked, the model is asked for a short summary of the assessment.

## Not changed

- The report assessment, the photo check and Around me.
