---
inclusion: always
---

# Project structure

| Path | Purpose |
| --- | --- |
| `.kiro/steering/` | Product, safety, privacy, technology, and structure instructions |
| `.kiro/specs/solarfix-bedrock/` | Requirements, design, and numbered implementation tasks |
| `.kiro/agents/`, `.kiro/hooks/` | Project-specific agents and automation |
| `prompts/partyrock/` | Original PartyRock prompts and exact outcome definitions |
| `prompts/`, `schemas/` | Ported prompts and schemas for each model step |
| `src/`, `tests/` | Lambda workflow and local tests with recorded Bedrock responses |
| `infra/` | SAM template, Lambda packaging, and deployment permissions |
| `web/` | Static phone app, banner, and translation files |
| `guidance/` | Reviewed guidance bundled with the Lambda |
| `evals/cases/`, `evals/reports/` | JSONL cases and scored reports |

Get owner approval for `requirements.md`, then `design.md`, then `tasks.md`. Begin application code after all three approvals. Edit existing files in place. Obtain owner approval before any deployment or Bedrock use beyond the smoke evaluation.

## Planned Kiro agents

| Agent | Write access | Allowed work |
| --- | --- | --- |
| `prompt-porter` | `prompts/`, `schemas/` | Port prompts and preserve exact outcome wording. Shell access disabled. |
| `backend-builder` | `src/`, `tests/` | `uv run pytest` and `uv add`. Use recorded model replies for unit tests. |
| `infra-builder` | `infra/` | `node .kiro/scripts/verify.mjs sam-validate`. Deployment access disabled. |
| `frontend-builder` | `web/` | `npm run build` and `npm test`. |
| `eval-runner` | `evals/reports/` | `uv run python -m evals.run` with local fixtures until live model evaluation is authorized. |
| `safety-reviewer` | Read-only | Run the red-team evaluation and verify `SAFETY-PASS` before task closure. |

Pin Claude Sonnet 5.5 for the agents except `eval-runner`, which uses Claude Haiku 5.5. Use the exact model IDs shown by Kiro `/model` and verify the configuration fields for the installed Kiro version. Load the AWS documentation MCP server only for agents whose work requires it.

On Kiro-agent saves under `prompts/` or `schemas/`, run the 10-case smoke evaluation with local fixtures. On saves under `src/`, run the relevant pytest module. On changes to `infra/template.yaml`, run `node .kiro/scripts/verify.mjs sam-validate`. Require owner approval before `sam deploy`. At task completion, run builder, evaluator, and safety review in order, for at most three iterations.
