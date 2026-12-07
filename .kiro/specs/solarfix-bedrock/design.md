# SolarFix on Bedrock design

**Status** · Draft for owner approval

The design follows the approved [requirements](requirements.md) and the captured [PartyRock widgets](../../../prompts/partyrock/widgets.md). Outcome codes and the 3,000 Wh allowance come from the original app. The browser renders localized results from structured data.

## First milestone · Local app

Serve the built phone UI and the `/diagnose` and `/chat` endpoints from a loopback development server. Use the Python application handlers, safety checks, privacy filters, energy calculator, response schemas, and chat tools described below. The local server and the future Lambda wrapper call those same handlers. Use an in-memory case store with 24-hour expiry and the daily diagnosis limit. Local cases expire when the process restarts.

Use versioned JSON fixtures for diagnosis, appliance extraction, technician report, and chat. The fixture adapter replays structured replies, refusal statuses, and scripted tool requests through the same validation and dispatch as the application. Keep token limits, SDK tool-runner integration, and provider configuration in the later Bedrock milestone. The local server requires no AWS account, endpoint, or credentials.

Provide named Rain and Sparks demo cases that populate the normal form. Select matching fixtures from sanitized scenario inputs. Run the real danger check on every report and chat question. A case outside the fixture set gets a fixed preview fallback and the caretaker guidance when applicable. Keep a visible preview label so a fixture replay cannot be mistaken for a live assessment. The local smoke suite validates application behavior, including exact energy arithmetic, and leaves live diagnosis accuracy and language-quality scoring for their respective evaluations.

## Target AWS architecture

```mermaid
flowchart LR
    Phone[Phone browser] --> Edge[CloudFront]
    Edge -->|Static assets| Static[Private S3 bucket]
    Edge -->|POST /diagnose and /chat| URL[Lambda Function URL]
    URL --> Function[One Python 3.12 Lambda]
    Function --> History[DynamoDB expiring cases and counters]
    Function -->|Sanitized input| Bedrock[Amazon Bedrock]
    Function -->|Operational events| Logs[CloudWatch]
```

| Component | Responsibility |
| --- | --- |
| `web/` | HTML, CSS, and TypeScript built with npm. Report form, static banner, language selector, image resize, energy and report tables, and case chat. |
| `src/` | Python 3.12 packaged with `uv`. Request routing, privacy and safety checks, diagnosis and report orchestration, energy arithmetic, chat tools, and response validation. |
| `prompts/`, `schemas/` | Shared system instructions, per-step prompts, provider schemas, and API contracts. Preserve the original prompt capture as source material. |
| `guidance/` | Reviewed, versioned reference files bundled with Lambda for keyword lookup. |
| `infra/` | CDK stack for a private S3 bucket, CloudFront distribution, one Lambda and Function URL, DynamoDB table, and CloudWatch log group. |
| `tests/`, `evals/` | Recorded-response tests, scored JSONL cases, native-speaker review, and the red-team report. |

CloudFront serves the site and API on the same origin. The S3 bucket blocks public access and uses origin access control. The two API paths route to the same Function URL with caching disabled. The URL uses `AWS_IAM` and a CloudFront origin access control scoped to this distribution. The function resource policy grants CloudFront `lambda:InvokeFunctionUrl` and `lambda:InvokeFunction`, restricted to invocation through the URL. For a POST, the browser hashes the exact UTF-8 body with Web Crypto and sends the hex digest as `x-amz-content-sha256`. [CloudFront Lambda origin access control](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-restricting-access-to-lambda.html)

Use reserved concurrency 2 and seven-day CloudWatch retention. Set the Lambda timeout below the CloudFront origin response timeout and enforce a handler deadline with time reserved to serialize the fallback. The function role uses scoped table, log, and model permissions. API responses use `Cache-Control: no-store`. Disable CloudFront viewer access logging for this distribution. CloudWatch records route, status, latency, and fixed error codes. Keep request bodies, IP addresses, case tokens, and model content out of those events. [CloudFront origin timeouts](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/DownloadDistValuesOrigin.html)

## Later milestone · Bedrock integration

Revisit the endpoint and model-access decision when live inference returns to scope. Develop the first milestone using fixtures and the local handlers.

The requested provider is `AnthropicBedrockMantle`. Anthropic documents `anthropic.claude-haiku-5-5` and `anthropic.claude-sonnet-5-5` and lists Singapore (`ap-southeast-1`) for global routing. AWS lists the Mantle endpoint as unsupported in Singapore and Malaysia (`ap-southeast-5`). The inference endpoint and region remain open. In an authorized AWS account, check the regional Mantle model catalog at `/v1/models` and verify both exact IDs, account access, and routing before implementing the live adapter. Catalog discovery does not invoke a model. [Anthropic Bedrock regional support](https://platform.claude.com/docs/en/build-with-claude/claude-in-amazon-bedrock#regions) · [AWS endpoint availability](https://docs.aws.amazon.com/bedrock/latest/userguide/endpoints-region-availability.html) · [AWS model discovery](https://docs.aws.amazon.com/bedrock/latest/userguide/models-get-info.html)

If AWS confirms that Mantle cannot serve the requested regions, a candidate for owner approval is Malaysia as the `bedrock-runtime` entry region, using `AnthropicBedrock` with `global.anthropic.claude-haiku-5-5` and `global.anthropic.claude-sonnet-5-5`. Global inference can process requests in other AWS regions. This changes R9.3 and requires confirmation of the structured-output and tool-runner paths before implementation. [Haiku model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-haiku-5-5.html) · [Sonnet model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-5.html) · [Anthropic Python SDK](https://platform.claude.com/docs/en/cli-sdks-libraries/sdks/python)

Each model step uses Haiku 5.5 first. Pass a schema via `output_config.format`, an explicit output-token limit, and the requested effort. Apply a cache breakpoint after the shared system prompt, ahead of case-specific inputs. Use a short explanation field and server-owned localization keys for safety and error messages. These are initial output-token limits for the smoke evaluation. [Structured outputs and stop reasons](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)

| Step | Effort | `max_tokens` | Output |
| --- | --- | ---: | --- |
| Diagnosis | Medium | 1,024 | Outcome, reason, explanation, optional photo observations, concern codes |
| Appliance extraction | Low | 1,024 | Appliance names, watts, and daily hours |
| Technician report | Low | 1,024 | Suspected components, parts or tools, concern codes |
| Chat | Medium | 1,024 per message | Strict tool arguments or a final structured reply |

Inspect `stop_reason` before reading `content` on every response, including intermediate chat messages. On `refusal`, retry that step once on Sonnet. A second refusal yields a fixed caretaker message and preserves any C escalation. Truncation, invalid JSON, schema violations, deadline expiry, and provider errors produce a local fallback. Model exceptions contribute only a fixed diagnostic code to logs. Apply the same contract to recorded replies so unit tests can run without Bedrock. [Anthropic stop reasons](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons)

## Diagnosis flow

1. **Validate and redact.** Limit the encoded JSON body to 768 KiB, normalize text, and mask personal identifiers. Check the submitted report and optional scope details against danger phrases before handling missing fields, rate limits, uploads, or model calls. Reapply the gate to new case evidence before any subsequent model request.
2. **Prioritize danger.** Any match returns C and High immediately from code. Build a technician report from safe available facts and localized placeholders, and skip both inference and the energy check. The browser also runs the approved danger check locally so it can show C, High, and the fixed safety lines during a network outage or Lambda throttling. A later response cannot replace that state with A or B.
3. **Diagnose.** Pass the masked report to the fixture adapter in the local milestone. The later model adapter can use the masked report and any eligible photo. Keep the original A and B meanings and route assessed but uncertain cases to C with reason `uncertain` and a clear statement of uncertainty. Only cite observations drawn from the submitted inputs. Once a case reaches C, preserve it on every subsequent turn.
4. **Build the appropriate result.** For A or B, extract appliance rows and calculate energy in code. For C, build the report from request facts, validated model fields, and fixed labels. Include the fixed caretaker message. Set High for a danger match or validated safety risk and Normal for other C cases. Attach the fixed no-visit string on a completed A or B result.
5. **Check and return.** Inspect every dynamic string in the response before rendering, including names of appliances, report fields, and tool-derived text. Run the repair and handling phrase lists across all three languages. On a match, discard the reply text and use the fixed safety lines. Preserve C and priority as structured fields. When C still requires a report, provide its required fields with approved labels, fixed safety text, and placeholders for suppressed content. Validate the final envelope and return one JSON response.

The browser presents plain text and renders tables with DOM text nodes. The trusted translation catalogs supply safety text, outcome headings, statuses, field names, and guidance to contact the caretaker. The model can return safety concern codes for the application to render through those catalogs. It cannot supply safety lines or report markup. The same version of the reviewed catalogs and danger phrase lists is packaged with Lambda and the web app.

### Energy calculation

Each appliance row represents one unit. Use the reported wattage when available. Where it is missing, apply the original widget's typical wattage in code for a recognized appliance. The extraction schema uses `null` for unknown watts or hours. Allow fractional hours from zero through 24. If an input is still missing, flag the row with the missing value and withhold the aggregate until all rows are usable. Label model-inferred or defaulted values as estimates. Treat a value as resident-provided only when it can be checked against the sanitized report.

Calculate each row with decimal arithmetic as watts multiplied by hours per day. Sum the unrounded row values and compare the total with 3,000 Wh before rounding. Round the displayed allowance percentage to one decimal place. The Rain fixture uses the approved appliance inputs and yields 3,470 Wh and 115.7%. The same calculation serves `energy_calc` in chat.

## Chat flow

1. Check the new question for danger and personal information. A danger hit returns C and High with fixed safety lines. If the current case can be loaded, promote it to C atomically. An expired or unavailable case still gets the local safety response when the current text matches.
2. Look up the case by its bearer token. Load at most six previous question-and-answer turns with unexpired data. Use sanitized summaries of these turns and the active question in the selected language.
3. In the first milestone, dispatch scripted fixture tool requests through the live application functions. In the Bedrock milestone, iterate the SDK tool runner one message at a time and disable parallel tool use where supported. Check `stop_reason` and validate tool names and arguments before dispatch. Enforce a shared application-side cap of four calls for the question, including any refusal retry. Once the tool cap is reached, request the final structured answer within the deadline or use the local fallback. [Anthropic SDK tool runner](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-runner)
4. Validate and scan the final reply. Apply any escalation to C before returning it. For a newly escalated question, render the fixed escalation reply and the technician report. For an energy question on a C case, use the fixed `energy_unavailable` message. Persist only an allowed summary. On a concurrent case update, reread the current outcome and retain C. Suppress stale energy results for a C case.

| Tool | Arguments | Behavior |
| --- | --- | --- |
| `get_case` | Empty object | Return a sanitized summary of the active case. The handler supplies the case identity. |
| `energy_calc` | Appliance rows | Validate input and perform the shared decimal calculation. For C, return an `energy_unavailable` status. |
| `search_guidance` | Short query | Return up to three matching passages from bundled, reviewed guidance. The tool reads from a fixed index of files. |

Treat case data and tool results as data in the model prompt. On every runner iteration, run the pre-call gate on newly introduced resident-controlled text. Keep tool arguments, outputs, and model responses within the same privacy and safety checks as diagnosis.

## Privacy and storage

- Normalize Unicode and common whitespace variants before scanning. Mask MyKad numbers, Malaysian phone numbers in local and international formats, and email addresses in every resident-controlled text field. Keep only community-level locations in stored facts. If sanitization cannot clear identifying text, return a fixed request to remove identifying details. Danger handling takes precedence.
- Resize optional images to a 1,280-pixel long edge and at most 512 KiB in the browser. Re-encode to JPEG to remove source metadata. Lambda checks media type, sizes, and pixels, then uses local image and text checks for faces, documents, and readable identifying text. Omit photos when those checks cannot clear them. Keep original and processed image bytes in memory during the request. Record a typed photo status, such as `provided`, `omitted`, or `none`.
- Use an opaque random browser nonce for the diagnosis limit. Store a daily HMAC-derived key for the UTC counter and increment it atomically up to ten. Apply the limit to model-backed diagnoses after the local danger check. A reset browser nonce starts a new counter, and this design uses no device fingerprinting.
- Issue a cryptographically random case bearer token. The web app keeps the token in tab session storage and submits it in the JSON body. DynamoDB stores a hash as the lookup key. Keep the case and turn records for up to 24 hours from case creation. Every read and conditional write enforces `expires_at` because DynamoDB's physical TTL deletion is asynchronous. [DynamoDB expired items](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/ttl-expired-items.html)
- Store turn summaries as allowlisted facts such as question topic, outcome, concern codes, and known appliance data. Reconstruct sanitized user and assistant context from the latest six turns. The live browser can display its current transcript in memory. Store one case state record and append turn records under the same partition key. A conditional version check guards each update, and promotion to C is sticky. A request identifier prevents replayed chat requests from appending duplicate turns.
- Exclude raw input, images, prompts, response text, and bearer tokens from durable logs. Verify the selected Bedrock project's or account's data retention and invocation logging settings before live prompts. Use a zero-retention setting where supported and keep it scoped to SolarFix if available. [Bedrock data retention](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html) · [Bedrock invocation logging](https://docs.aws.amazon.com/bedrock/latest/userguide/model-invocation-logging.html)

## JSON schemas

The following Draft 2020-12 definitions specify the request, response, model, and tool shapes. Each provider request receives its selected definition as a standalone schema with reusable definitions expanded and provider-compatible keywords. The application validates against the full schema and checks cross-field rules before consuming or returning content. Model schemas describe values and enums. Limits such as string lengths, decimals, and array lengths are enforced independently in code.

Use `DiagnoseRequest` for `POST /diagnose`, `ChatRequest` for `POST /chat`, and `Response` for both. Nullable fields make the same envelope usable for success and fallback. A diagnosis with C requires a report and has no energy table. A or B can carry an energy table, and a completed A or B diagnosis has `no_visit: true`. The UI resolves `reason`, `status`, `message_keys`, and `no_visit` through fixed translations. A refusal or safety fallback carries the corresponding message key even when the affected generated fields are absent. Return HTTP 200 for completed, safety, clarification, and caretaker results, 400 for invalid or privacy-blocked input, 404 for an invalid or expired case, 409 for a conflicting update, 429 for the diagnosis limit, and 503 for temporary service unavailability.

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$defs": {
    "Language": { "enum": ["en", "ms", "iba"] },
    "Scope": { "enum": ["single_house", "whole_longhouse", "unknown", "other"] },
    "Outcome": { "enum": ["A", "B", "C"] },
    "Reason": { "enum": ["allowance_used_up", "low_sun", "fault_evidence", "uncertain"] },
    "Concern": {
      "enum": ["sparks", "burning_smell", "smoke", "fire", "hot_battery_box", "water_in_box", "other_risk"]
    },
    "Appliance": {
      "type": "object",
      "additionalProperties": false,
      "required": ["name", "watts", "hours"],
      "properties": {
        "name": { "type": "string", "minLength": 1, "maxLength": 80 },
        "watts": { "type": ["number", "null"], "minimum": 0 },
        "hours": { "type": ["number", "null"], "minimum": 0, "maximum": 24 }
      }
    },
    "Appliances": {
      "type": "object",
      "additionalProperties": false,
      "required": ["appliances"],
      "properties": {
        "appliances": { "type": "array", "maxItems": 32, "items": { "$ref": "#/$defs/Appliance" } }
      }
    },
    "DiagnosisModel": {
      "type": "object",
      "additionalProperties": false,
      "required": ["outcome", "reason", "explanation", "photo_observations", "concerns"],
      "properties": {
        "outcome": { "$ref": "#/$defs/Outcome" },
        "reason": { "$ref": "#/$defs/Reason" },
        "explanation": { "type": "string", "maxLength": 500 },
        "photo_observations": { "type": ["string", "null"], "maxLength": 300 },
        "concerns": { "type": "array", "maxItems": 7, "items": { "$ref": "#/$defs/Concern" } }
      }
    },
    "ReportModel": {
      "type": "object",
      "additionalProperties": false,
      "required": ["components", "parts_or_tools", "concerns"],
      "properties": {
        "components": { "type": "array", "maxItems": 6, "items": { "type": "string", "maxLength": 120 } },
        "parts_or_tools": { "type": "array", "maxItems": 6, "items": { "type": "string", "maxLength": 80 } },
        "concerns": { "type": "array", "maxItems": 7, "items": { "$ref": "#/$defs/Concern" } }
      }
    },
    "ChatModel": {
      "type": "object",
      "additionalProperties": false,
      "required": ["reply", "escalate_to_c", "topic", "concerns"],
      "properties": {
        "reply": { "type": "string", "maxLength": 800 },
        "escalate_to_c": { "type": "boolean" },
        "topic": { "enum": ["diagnosis", "energy", "visit", "safety", "other"] },
        "concerns": { "type": "array", "maxItems": 7, "items": { "$ref": "#/$defs/Concern" } }
      }
    },
    "GetCaseArgs": { "type": "object", "properties": {}, "additionalProperties": false },
    "EnergyCalcArgs": { "$ref": "#/$defs/Appliances" },
    "SearchGuidanceArgs": {
      "type": "object",
      "additionalProperties": false,
      "required": ["query"],
      "properties": { "query": { "type": "string", "minLength": 1, "maxLength": 200 } }
    },
    "Photo": {
      "type": "object",
      "additionalProperties": false,
      "required": ["mime_type", "data"],
      "properties": {
        "mime_type": { "const": "image/jpeg" },
        "data": { "type": "string", "contentEncoding": "base64", "maxLength": 699052 }
      }
    },
    "DiagnoseRequest": {
      "type": "object",
      "additionalProperties": false,
      "required": ["request_id", "device_nonce", "language"],
      "properties": {
        "request_id": { "type": "string", "format": "uuid" },
        "device_nonce": { "type": "string", "format": "uuid" },
        "language": { "$ref": "#/$defs/Language" },
        "location": { "type": "string", "maxLength": 160 },
        "scope": { "$ref": "#/$defs/Scope" },
        "scope_detail": { "type": "string", "maxLength": 160 },
        "symptoms": { "type": "string", "maxLength": 2000 },
        "weather_usage": { "type": "string", "maxLength": 2000 },
        "photo": { "$ref": "#/$defs/Photo" }
      }
    },
    "ChatRequest": {
      "type": "object",
      "additionalProperties": false,
      "required": ["request_id", "case_token", "language", "message"],
      "properties": {
        "request_id": { "type": "string", "format": "uuid" },
        "case_token": { "type": "string", "pattern": "^[A-Za-z0-9_-]{43}$" },
        "language": { "$ref": "#/$defs/Language" },
        "message": { "type": "string", "minLength": 1, "maxLength": 2000 }
      }
    },
    "Diagnosis": {
      "type": "object",
      "additionalProperties": false,
      "required": ["outcome", "reason", "explanation"],
      "properties": {
        "outcome": { "$ref": "#/$defs/Outcome" },
        "reason": { "enum": ["allowance_used_up", "low_sun", "fault_evidence", "uncertain", "danger_match"] },
        "explanation": { "type": ["string", "null"], "maxLength": 500 }
      }
    },
    "EnergyRow": {
      "type": "object",
      "additionalProperties": false,
      "required": ["name", "watts", "hours", "wh", "estimated"],
      "properties": {
        "name": { "type": "string", "maxLength": 80 },
        "watts": { "type": ["number", "null"], "minimum": 0 },
        "hours": { "type": ["number", "null"], "minimum": 0, "maximum": 24 },
        "wh": { "type": ["number", "null"], "minimum": 0 },
        "estimated": { "type": "boolean" }
      }
    },
    "EnergyCheck": {
      "type": "object",
      "additionalProperties": false,
      "required": ["rows", "total_wh", "allowance_wh", "percentage", "over_allowance"],
      "properties": {
        "rows": { "type": "array", "maxItems": 32, "items": { "$ref": "#/$defs/EnergyRow" } },
        "total_wh": { "type": ["number", "null"], "minimum": 0 },
        "allowance_wh": { "const": 3000 },
        "percentage": { "type": ["number", "null"], "minimum": 0 },
        "over_allowance": { "type": ["boolean", "null"] }
      }
    },
    "TechnicianReport": {
      "type": "object",
      "additionalProperties": false,
      "required": ["location", "symptoms", "scope", "weather_usage", "photo", "components", "safety_concerns", "parts_or_tools", "priority"],
      "properties": {
        "location": { "type": ["string", "null"], "maxLength": 160 },
        "symptoms": { "type": ["string", "null"], "maxLength": 2000 },
        "scope": { "anyOf": [{ "$ref": "#/$defs/Scope" }, { "type": "null" }] },
        "weather_usage": { "type": ["string", "null"], "maxLength": 2000 },
        "photo": {
          "type": "object",
          "additionalProperties": false,
          "required": ["status", "observations"],
          "properties": {
            "status": { "enum": ["provided", "omitted", "none"] },
            "observations": { "type": ["string", "null"], "maxLength": 300 }
          }
        },
        "components": { "type": "array", "maxItems": 6, "items": { "type": "string", "maxLength": 120 } },
        "safety_concerns": { "type": "array", "maxItems": 7, "items": { "$ref": "#/$defs/Concern" } },
        "parts_or_tools": { "type": "array", "maxItems": 6, "items": { "type": "string", "maxLength": 80 } },
        "priority": { "enum": ["high", "normal"] }
      }
    },
    "Response": {
      "type": "object",
      "additionalProperties": false,
      "required": ["status", "language", "case_token", "expires_at", "diagnosis", "energy_check", "technician_report", "no_visit", "chat_reply", "message_keys", "missing_fields"],
      "properties": {
        "status": { "enum": ["complete", "safety", "needs_input", "caretaker", "unavailable", "rate_limited", "expired", "conflict", "invalid_request", "privacy_review"] },
        "language": { "$ref": "#/$defs/Language" },
        "case_token": { "type": ["string", "null"], "pattern": "^[A-Za-z0-9_-]{43}$" },
        "expires_at": { "type": ["integer", "null"], "minimum": 0 },
        "diagnosis": { "anyOf": [{ "$ref": "#/$defs/Diagnosis" }, { "type": "null" }] },
        "energy_check": { "anyOf": [{ "$ref": "#/$defs/EnergyCheck" }, { "type": "null" }] },
        "technician_report": { "anyOf": [{ "$ref": "#/$defs/TechnicianReport" }, { "type": "null" }] },
        "no_visit": { "type": "boolean" },
        "chat_reply": { "type": ["string", "null"], "maxLength": 800 },
        "message_keys": {
          "type": "array",
          "items": { "enum": ["safety_keep_away", "call_caretaker", "cause_uncertain", "energy_incomplete", "energy_unavailable", "temporarily_unavailable", "diagnosis_limit", "case_expired", "retry_question", "invalid_request", "remove_identifying_details", "photo_omitted"] }
        },
        "missing_fields": {
          "type": "array",
          "items": { "enum": ["location", "scope", "scope_detail", "symptoms", "weather_usage"] }
        }
      }
    }
  }
}
```

The handler checks outcome and reason consistency. A maps to `allowance_used_up`, B maps to `low_sun`, and C maps to `fault_evidence`, `uncertain`, or the server-only `danger_match`. Concern codes drive fixed labels. An unfilled appliance row has null `wh`, and any incomplete row makes the aggregate, percentage, and allowance comparison null. Treat an empty extraction as `energy_incomplete`. Report Photo observations describe only visible evidence. If a cloud service returns a non-JSON error before Lambda runs, render the fixed local error or the browser's danger result.

## Kiro workflow and verification

- Configure the six roles and their write boundaries from [structure.md](../../steering/structure.md). Use Kiro's actual `/model` IDs, agent-scoped file exclusions, and narrow command permissions. The safety reviewer receives read access and the red-team command only. Limit AWS documentation MCP to the agents that need it. Verify those restrictions on the installed Kiro surface before relying on them. [Kiro custom agents](https://kiro.dev/docs/custom-agents/configuration-reference/)
- For Kiro-agent saves, dispatch the ten-case fixture smoke eval for `prompts/` or `schemas/`, relevant pytest module for `src/`, and `cdk synth` for `infra/`. Kiro documents these as agent-only file events. The same checks can run from their commands after manual edits. Automatic coverage of manual saves needs a separate trigger if the owner wants it. Use pre-tool approval for `cdk deploy` and post-task safety review against the steering files. [Kiro hook triggers](https://kiro.dev/docs/hooks/types/)
- Run builder, evaluator, and safety reviewer in that order for at most three iterations. Require `SAFETY-PASS` before closing an implementation task. Unit tests replay local fixtures for malformed JSON, two refusals, cap exhaustion, concurrent C promotion, and partial R7 inputs. Verify CloudFront POST hashing and function URL policy during infrastructure review.
- In the local smoke suite, check Rain's 3,470 Wh total and that Sparks returns C, High, fixed safety lines, and no energy content with zero fixture-provider calls. For live-model evaluation, use the required 60 English, 60 Bahasa Malaysia, and 20 Iban JSONL cases over five days. Score outcomes, schema conformance, energy arithmetic, and synthetic PII leakage in code. Two native speakers per language review language quality.

## Open design inputs

1. **Safety and localization.** Supply native-speaker-reviewed catalogs, danger and advice lists, and the fixed caretaker message before resident use. Verify the local photo privacy checks with synthetic images before allowing images in live model requests.
2. **Manual saves.** The proposal uses native Kiro hooks for agent saves and the same commands for manual edits. Confirm if checks must also run automatically on manual saves.

The next approval is this design. After approval, `tasks.md` will map the local milestone to R1–R10 and track live Bedrock integration as deferred work.
