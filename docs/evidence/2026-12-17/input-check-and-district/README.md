# Nonsense-input check and weather district for any SARES longhouse (17 December 2026)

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

## On the live site, after the deploy (17 December, 15:18–15:19 MYT)

| Test | Result | Screenshot |
|---|---|---|
| Nonsense ("asdfgh jkl ???") in "What happened?" | **"Invalid input. Please try again."** only; no questions, no case (HTTP 200) | [nonsense-symptoms.png](live/nonsense-symptoms.png) |
| Nonsense in "Recent weather and usage" | The same | [nonsense-weather_usage.png](live/nonsense-weather_usage.png) |
| Village "Rh Pengabang (Rh Seli), Ng Semirah, Sg Bena" as listed | Exact lookup: Kapit weather straight away, no AI | [district-exact.png](live/district-exact.png) |
| "Rh Pengarang, Sg Bena" (not in the list) | AI suggests **"Weather for: Kapit district?"** with Kapit and Not sure; a tap loads Kapit's weather | [district-ai.png](live/district-ai.png), [district-ai-tapped.png](live/district-ai-tapped.png) |
| The typed rainy-nights report | Still assessed: outcome B (HTTP 200) | [typed-result.png](live/typed-result.png) |

All results: [live-checks-1518.json](live/live-checks-1518.json).

**What went wrong first.** The 15:13 deploy (`e2d408b`) left `config/sares-villages.json` out of the Lambda package, so for about 5 minutes (15:13 to 15:18 MYT) every report and weather lookup on the live site failed with HTTP 503. Fixed in `794d815`, deployed at 15:18; a new test ([test_package_assets.py](../../../../tests/test_package_assets.py)) now checks that every file the code reads is packaged.
