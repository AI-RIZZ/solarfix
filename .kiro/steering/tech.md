---
inclusion: always
---

# Technology and workflow

- Build the first milestone as a local phone-friendly app with the same `/diagnose` and `/chat` contracts, an in-memory case store, and fixture responses. Run it without AWS credentials. Defer live Bedrock, model access verification, and live-model evaluation to a later milestone.
- Use Python 3.12 with `uv`. Run `/diagnose` and `/chat` on a single Lambda behind a regional API Gateway REST API. Use AWS SAM for infrastructure, DynamoDB for expiring chat history, and CloudWatch with short log retention. Serve the static phone app from S3 and CloudFront.
- Apply the abuse limit of 10 diagnoses per device per day and the API Gateway throttle for the shared preview. Lambda uses the regional shared concurrency pool. Preserve the deterministic danger response when a model-backed request cannot proceed.
- The requested SDK client is `AnthropicBedrockMantle`, using `anthropic.claude-haiku-5-5` for routine calls and `anthropic.claude-sonnet-5-5` for one refusal retry. Use medium effort for diagnosis and chat, low effort for extraction, `max_tokens` on every call, and prompt caching for the shared system prompt. Check `stop_reason` before reading content. After a second refusal, return the fixed caretaker message.
- Ask for schema-constrained JSON from every model step and validate returned data in the application. For chat, validate tool arguments and final reply JSON. Render tables in the web app. Extract appliance names, watts, and hours with the model, and calculate Wh, totals, and allowance comparisons in code.
- Run diagnosis in this order. Validate and mask inputs, check danger, classify the case, run the energy check for A or B or generate a technician report for C, then scan the output and return one JSON response.
- Use the SDK tool runner for chat and cap execution at four tool calls per question, including across a refusal retry. Expose `get_case`, the shared `energy_calc`, and `search_guidance` over bundled files. Keep the application within the stated stack and use the deterministic safeguards in [safety.md](safety.md).

## Bedrock region verification for the live milestone

The preferred region is Malaysia (`ap-southeast-5`), with Singapore (`ap-southeast-1`) as the fallback. Anthropic documents both exact model IDs and lists Singapore for global routing. AWS marks `bedrock-mantle` unsupported in both regions. Leave the SDK and region pairing unresolved pending confirmation from AWS or an approved account-level check. [Anthropic Bedrock documentation](https://platform.claude.com/docs/en/build-with-claude/claude-in-amazon-bedrock) · [AWS endpoint availability](https://docs.aws.amazon.com/bedrock/latest/userguide/endpoints-region-availability.html)
