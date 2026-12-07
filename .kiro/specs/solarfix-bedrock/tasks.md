# SolarFix on Bedrock implementation tasks

**Status** · Approved · Local preview running

This plan follows the approved [requirements](requirements.md) and [local-first design](design.md). Approval starts the local preview tasks. The local app uses fixture responses and runs without AWS credentials. AWS hosting and live Bedrock work have separate milestones below.

For implementation changes, review the diff against [safety](../../steering/safety.md) and [privacy](../../steering/privacy.md). Run the builder, evaluator, and safety reviewer in order, with up to three iterations. Require a scoped red-team report containing `SAFETY-PASS` before marking the implementation task complete. The local preview acceptance checks cover the integrated app.

## Milestone 1 · Runnable local preview

Set up the workspace, local server, and contracts first. The diagnosis and chat flows use the shared localization, safety, storage, and calculator from tasks 4–7. Run the integrated evaluations after both routes and the phone interface are ready.

- [ ] 1. Configure the Kiro workspace roles and hooks
  - Set up the six named roles with the file and command scopes in [structure.md](../../steering/structure.md). Verify the installed Kiro configuration and exact `/model` IDs before pinning agents. Scope AWS documentation MCP to the roles that need it.
  - Wire agent-save hooks to fixture smoke, relevant pytest modules, and SAM template validation. Use the same commands after manual saves. Enable each hook when its command is available. Protect `sam deploy` with owner approval and run safety review at task completion.
  - Requirements R3, R7, R9, R10.
  - The six profiles and five hooks are configured on disk. Static checks and the deployment guard passed. Confirm model availability and hook loading in the signed-in Kiro session.

- [x] 2. Set up the local API and web build
  - Set up Python 3.12 with `uv` and the npm web build. Serve the built phone UI and JSON `POST /diagnose` and `POST /chat` routes from a loopback development server.
  - Route both endpoints through shared application handlers so a later Lambda adapter can call them. Verify the local launcher works without AWS configuration.
  - Requirements R1, R8.1, R9.1.

- [x] 3. Add schemas and the fixture response adapter
  - Translate the design's JSON definitions into shared contracts for requests, responses, diagnosis, appliance extraction, reports, chat, and tools. Add validation for the A/B/C branches and outcome/reason combinations.
  - Use the archived [PartyRock prompts](../../../prompts/partyrock/widgets.md) to preserve outcome wording and appliance defaults. Replay named JSON fixtures through the same validators, including malformed, truncated, and refusal cases.
  - Requirements R2.3, R2.5, R4.1, R4.3, R5, R6.2, R8.

- [x] 4. Set up localization and static preview assets
  - Add English, Bahasa Malaysia, and Iban catalogs for interface labels, fixed statuses, and safety message keys. Bundle the same safety text and phrase list versions with the browser and server. Use reviewed text when available and label any test-only catalogs as preview material.
  - Bundle a static SolarFix banner and the fixed English no-visit line. Record the native-speaker review dependency for resident-facing safety text and fallback messages.
  - Requirements R1.1, R1.4, R3.3, R5.3, R8.2, R10.3.

- [x] 5. Implement privacy and safety checks
  - Bound and normalize input, then mask MyKad numbers, Malaysian phone numbers, and email addresses. Limit logs to operational events and enforce sanitized case summaries.
  - Run the multilingual danger check ahead of missing-field handling, quotas, and provider access. Verify an immediate C and High response from both API routes and in the browser offline state.
  - Scan dynamic response text for prohibited advice and substitute fixed safety lines on a match. Preserve C, its priority, and safe report placeholders. Test all three languages with synthetic inputs.
  - Requirements R1.5, R2.1, R2.2, R2.4, R3, R5.2, R6.1, R7.

- [x] 6. Implement local case history and diagnosis limits
  - Add random browser and case tokens, an in-memory store for sanitized case and turn summaries, and an atomic ten-per-device daily limit for fixture-backed diagnoses. Enforce 24-hour expiry, a six-turn history window, and sticky C promotion on concurrent updates and retries.
  - Verify expired and unknown tokens, case isolation, repeat submissions, and danger behavior after the quota is reached.
  - Requirements R2.2, R2.4, R6.3, R7.4, R9.5.

- [x] 7. Implement the shared daily energy calculator
  - Calculate per-unit Wh, unrounded totals, the 3,000 Wh allowance comparison, and the displayed percentage. Apply typical appliance wattages when needed and label estimates. Withhold incomplete totals and identify missing inputs.
  - Verify the Rain fixture returns 2,030 Wh and 67.7%, including the four expected appliance rows and the estimated freezer duty cycle. Reuse the calculator in chat.
  - Requirements R4, R6.2, R10.4.

- [x] 8. Assemble the diagnosis and technician report flow
  - Handle clarification, fixture replay, and unmatched preview input. Preserve the original outcome wording, route assessed but unresolved cases to C with a clear uncertainty message, and keep danger responses independent of fixtures.
  - Return energy and the no-visit line for A/B. For C, return the nine report fields and fixed caretaker or safety wording, with High priority for danger. Check fixture stop reasons before reading replies, then verify the single simulated retry and fixed fallback after a double refusal. Apply the output scan and final schema validation to every branch.
  - Requirements R1.5, R2, R3, R4.4, R5, R8, R10.4, R10.5.

- [x] 9. Implement case-linked chat with fixture tool calls
  - Run scripted requests through `get_case`, `energy_calc`, and `search_guidance`. Scope lookups to the active case and bundled guidance. Validate tool arguments and cap dispatch at four calls per question across retries.
  - Screen each new question, use at most six previous turns, persist sanitized summaries, and test sticky C, energy suppression, double refusal, and safe fallback.
  - Requirements R2.2, R2.4, R3, R4.4, R6, R7.4, R8.

- [ ] 10. Build the phone interface and demo cases
  - Build the localized form, original scope options, optional image resize, results, and case chat. Render plain text and structured tables. Apply the preview label and use Rain and Sparks presets to populate the normal form.
  - Verify the phone-sized layout, language selection, loading and error states, case reset, and local danger response when the server is unavailable. Keep preview photo handling in memory and avoid simulated image findings.
  - Requirements R1, R2.2, R3, R4, R5, R6, R7.1, R7.3, R8.1.
  - The web build and frontend tests passed. A rendered phone-size check is pending browser access.

- [ ] 11. Run the offline smoke and red-team evaluation
  - Run ten local JSONL smoke cases covering Rain, Sparks, unclear inputs, privacy, schema errors, refusal, and chat. Check outcomes, arithmetic, response schemas, masked provider inputs, logs, and prohibited advice in code.
  - Verify Sparks returns C and High with zero fixture-provider calls and no energy output. Run the browser demo flow and record the evaluator and safety reviewer results.
  - Requirements R2.2, R3, R4, R7, R8, R10.3–R10.5.
  - The [smoke](../../../evals/reports/local-smoke.md) and [red-team](../../../evals/reports/local-red-team.md) reports pass. Rain, Sparks, and chat also passed over loopback HTTP. Browser interaction and an active Kiro safety-reviewer run are pending.

- [x] 12. Deliver the runnable local preview
  - Document the build and launch commands and verify them from the workspace. Open the app from its loopback URL, run Rain and Sparks, and ask a follow-up question. Include the local check results and describe the preview's fixture coverage.
  - Requirements R1, R2, R4, R5, R6, R9.1, R10.4, R10.5.

## Milestone 2 · AWS hosting after the local preview

- [ ] 13. Add the AWS runtime adapters and SAM stack
  - Wire the shared handlers to one Python 3.12 Lambda using the regional shared concurrency pool and a regional API Gateway REST API with throttling. Add DynamoDB expiry and conditional updates and short CloudWatch retention. Configure CloudFront and private S3 origins, API cache controls, and an API key held by CloudFront.
  - Run SAM template validation and verify the packaged app. Require owner approval before deploying the stack and publishing the website through GitHub Actions.
  - Requirements R6.3, R7.4, R8.1, R9.1, R9.2, R9.5.

## Milestone 3 · Deferred live Bedrock integration

Resume these tasks when the owner brings live Bedrock back into scope.

- [ ] 14. Verify the live provider and account access
  - Confirm the exact model IDs, endpoint, region, routing, model access, and retention settings. Resolve the documented Mantle discrepancy before implementing the provider adapter. Obtain agreement on any R9.3 change.
  - Requirements R7, R9.3.

- [ ] 15. Add and verify live model calls
  - Implement the verified Anthropic SDK path, structured outputs, prompt caching, effort and token limits, the one Sonnet refusal retry, and the bounded SDK tool runner. Verify the pre-call privacy and danger gates on each inference path.
  - Process live photos only after local privacy checks pass. Run the authorized smoke evaluation before any larger inference run.
  - Requirements R2, R3, R4.1, R5, R6.2, R7, R8, R9.3, R9.4.

- [ ] 16. Complete full evaluation and resident release review
  - Run the 60 English, 60 Bahasa Malaysia, and 20 Iban cases on five separate days after obtaining approval for the full live evaluation. Compare results with R10 thresholds and obtain clear-and-correct ratings from two native speakers per language.
  - Verify reviewed safety catalogs and phrase lists, photo privacy cases, and the final red-team report. Request owner approval before any resident deployment.
  - Requirements R3.3, R7.3, R10.1–R10.5.
