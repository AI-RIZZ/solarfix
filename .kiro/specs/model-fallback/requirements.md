# Requirements: models and fallback

Note: this spec was written on 17 December 2026, after the changes were built and deployed. It records the plan and the rules SolarFix now follows when it calls a model. Commits from 16 December 14:29 to 17 December 10:09.

## One-page plan

- **Problem:** on 8 December every answer came from one Bedrock model. On 16 December the new 5.5 models could not be called on this account's Bedrock (quota 0), so photos were skipped and a photo of bare wires came back as "working normally". One slow or busy model meant no answer for the family.
- **User:** a resident of a SARES longhouse in Sarawak sending a report at night, when a missing answer leaves them in the dark.
- **What will change:** SolarFix asks Claude Haiku 5.5 through the CendekiAwan gateway first, tries a backup gateway model when that fails quickly, and then Amazon Bedrock with the guardrail, so the resident always gets an answer. Photos go to a model that can read them.
- **How we will show it:** send a Rainy days report and a Sparks report with photos, then open the logs: text answered by `haiku-5.5`, photos answered on Bedrock.
- **Done when:** the checks below pass, and the three typical uses (Rainy days report, Sparks report, Around me) still work.

## Requirements (EARS)

1. THE SYSTEM SHALL send text reports, the report chat, the energy planner, the district lookup and the Around me sentence to Claude Haiku 5.5 through the CendekiAwan gateway first.
2. WHEN the gateway model fails quickly, THE SYSTEM SHALL try the backup gateway model (`gpt-6-luna`) for text.
3. WHEN no gateway model answers, THE SYSTEM SHALL send the same request to Amazon Bedrock (Claude Haiku 4.5), with the guardrail attached.
4. WHEN the gateway returns 429, THE SYSTEM SHALL stop calling the gateway for 10 minutes.
5. THE SYSTEM SHALL start a gateway call only when enough time is left for the Bedrock fallback inside the 27-second Lambda.
6. WHEN a report has photos, THE SYSTEM SHALL read them with the photo model (Claude Sonnet 4.6 on Bedrock) if the gateway cannot, then Claude Haiku 4.5; WHEN no time is left for the photo, THE SYSTEM SHALL finish the report without it and say so.
7. WHEN the resident's words or the gateway's answer are blocked by the Bedrock guardrail, THE SYSTEM SHALL let Bedrock, with the guardrail, give the answer instead.
8. WHEN a model refuses an ordinary question, THE SYSTEM SHALL retry once on the refusal model (Claude Sonnet 4.6).
9. WHEN a 5.5 model is called, THE SYSTEM SHALL send no temperature and turn reasoning off, so the token limits are not used up.
10. WHEN a call falls back, THE SYSTEM SHALL log the model, the job kind, the size and the reason, and SHALL NOT log the resident's words.
