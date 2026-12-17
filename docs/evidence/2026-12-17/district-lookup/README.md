# Weather district for any SARES longhouse (17 December 2026)

Commit `fa111bd`. The report's "Longhouse or village" text decides which district's weather the assessment uses.

## Exact lookup, in code ([forecast.py](../../../../src/solarfix/forecast.py), [tests](../../../../tests/test_district_lookup.py))

All 546 SARES villages typed as listed in [sares-villages.json](../../../../config/sares-villages.json):

| | Own district | No district | Wrong district |
|---|---|---|---|
| Before ("district name anywhere in the text") | 62 | 469 | 15 (e.g. "Long Miri" → Miri, "Rh Anthony Bau" → Bau) |
| After (exact village or district lookup) | **545** | 1 | **0** |

## AI district step, only when the exact lookup finds nothing

[evals/district_check.py](../../../../evals/district_check.py) sent 28 places straight to the gateway's district step (Claude Haiku 5.5), with the SARES village list in the prompt: the 8 places from the brief and 20 SARES names with one word misspelt or left out. [Results](ai-district-check-1505.json):

| Right district first | Right district in the 3 suggestions | "my house" | Miss |
|---|---|---|---|
| **24 of 28** | **27 of 28** | no suggestion (right) | "Rh Biint" (Bintulu): no suggestion |

**Cost per AI lookup:** about 14,700 input tokens (the village list is most of it), USD 0.045 for the 28 calls on the gateway, so **about USD 0.0016 per lookup**. If the gateway fails and Bedrock answers (Claude Haiku 4.5, USD 1 per million input tokens), about USD 0.015. Places found by the exact lookup cost nothing.
