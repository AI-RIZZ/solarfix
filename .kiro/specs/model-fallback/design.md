# Design: models and fallback

## Models

| Setting | Model | Where | Job |
|---|---|---|---|
| `GatewayModel` | `haiku-5.5` | CendekiAwan gateway | First choice for all text |
| `GatewayBackupModel` | `gpt-6-luna` | CendekiAwan gateway | Text backup after a quick failure |
| `PrimaryModel` | Claude Haiku 4.5 | Bedrock, guardrail on | Fallback for text |
| `PhotoModel` | Claude Sonnet 4.6 | Bedrock, guardrail on | Photos |
| `RefusalModel` | Claude Sonnet 4.6 | Bedrock, guardrail on | One retry after a refusal |

The model choice and the Lab 2 test behind it are in `docs/model-choice.md`.

## Flow (`src/solarfix/gateway.py`, `GatewayClient.converse`)

1. If the guardrail blocks the resident's words (`ApplyGuardrail`, INPUT), send the request to Bedrock, which gives the usual refusal.
2. For each gateway model (photos: the first only): skip if less than 21 s is left (12 s for a photo) or the gateway is paused after a 429.
3. Send with a 10 s read timeout. If the guardrail blocks the answer (`ApplyGuardrail`, OUTPUT), go to Bedrock.
4. On a refusal, stop and go to Bedrock. On an error, log `event=gateway_fallback` and try the next model.
5. Bedrock answers. A photo needs 15 s left, or the report goes on without it.

The gateway runs in another account and cannot carry the guardrail, which is why steps 1 and 3 call `ApplyGuardrail` (`src/solarfix/guardrail.py`).

## Tools over the gateway

The gateway ignores tool definitions. Chat and the planner write the tools and the answer schema into the prompt; the model returns `{"tool", "arguments"}` as JSON, which the app validates and runs as before.

## Settings

All model IDs are stack parameters in `infra/template.yaml`, so a model can change without a code change.
