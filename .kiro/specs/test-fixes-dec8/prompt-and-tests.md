# Prompt review and acceptance plan

## Proposed prompt diff

The following diff shows the targeted instruction changes. Keep current instructions for photo observations, component suggestions, safe language, privacy and the structured response format wherever they remain applicable. Diagnosis without a new photo uses the same factual extraction rules. The existing chat, photo-check and Around me prompts are outside this change.

```diff
--- Bedrock assessment and legacy diagnosis instructions
+++ Proposed diagnosis fact extraction
-Classify the report using A/working_normally, B/low_sun, B/allowance_used_up, or C.
-Consider the Open-Meteo estimate alongside the resident's evidence. Two or more low days support B/low_sun. Three normal days and early cutoffs support C.
-Choose clarification questions and explain the leading cause based on your assessment.
+Extract facts stated by the resident. Return reported_weather as rain, cloud, rain_and_cloud, sunny, or not_stated. A rainy forecast mentioned by the resident is distinct from rain they observed.
+Record an explicitly reported number of nights with a power cut, or repeated nighttime cuts when the resident says this happens regularly. Record explicit total power loss, evidence of normal operation, explicit allowance cutoff and observable fault facts. Leave unsupported facts unset.
+Use the existing photograph instructions for factual observations only when an image is provided.
+Return wording for supported facts in the requested language where the application uses it. Do not choose the outcome, reason, priority, safety verdict, weather verdict or follow-up question. Never provide instructions for handling solar equipment.

--- Bedrock appliance extraction instructions
+++ Proposed appliance fact extraction
-For hours use the stated duration, or estimate every evening as 4, overnight or all night as 10, all day or always on as 24, and sometimes as 1.
+Return appliances as [{name, qty, watts, hours}]. Use the name the resident reported. Extract the stated quantity or use 1. Set watts and hours only where the resident explicitly supplied a value, and use null otherwise.
+Keep separate entries when the resident specified different watts or hours for devices of the same kind. An outage symptom alone gives no appliance usage.
+Do not infer duration, fill defaults, calculate Wh, or decide whether the allowance was used up.
```

Set diagnosis extraction temperature to 0. Application code supplies classification, safety instructions, energy arithmetic and weather templates. Retain the existing model refusal and validated-output handling. Regression tests will cover both the current browser report and existing diagnosis clients that omit `assessment_version`.

## Acceptance matrix

| Fix | Expected file changes | Acceptance checks | Result |
| --- | --- | --- | --- |
| 1 · Place names | Browser/server report safety paths, new place catalog, package loaders | S2 as typed and `Di Sungai Asap, lampu padam pukul 8 malam` do not trigger. Genuine `Ada asap dari bilik bateri` and `Asap keluar dari inverter di Sungai Asap` trigger C/High. Confirm real `asap` still triggers even if a resident types `asap` as the location. Verify catalog words in English, Bahasa Malaysia and Iban and unchanged Sparks behavior. | Planned |
| 2 · Energy table | Diagnosis extraction, contracts, Python math, energy render/manual calculator, shared aliases and defaults | S2 provides rice cooker, fridge and speaker with quantities and figures. S5 counts four LEDs and shows the fridge duty-cycle note. Submit the same report three times and compare table values and ordering. An unknown blender remains visible and uncounted, with a known subtotal when mixed with recognized appliances. Cover rounding, saved cases, explicit units and offline parity. | Planned |
| 3 · Weather diagnosis | Assessment rules, contracts, language templates, report renderer and regression tests | S5 under allowance with trusted zero-low-day history produces C and all five approved lines. Sunny input shows only lines 2–4. Two low days support B. An incomplete total prompts one appliance question. Missing history preserves existing results. Test readings between the low and normal thresholds, sticky C, existing High priority, and byte-identical report/share output except the new row. | Planned |
| 4 · Missing weather | Report submit, forecast request state, Lambda fallback and weather cache | Submit immediately after typing a known place. Verify current in-flight evidence or the server fallback supplies the history. Mock timeout and stale, corrupt or wrong-place tokens. Confirm no fallback on immediate danger and no failure of diagnosis when Open-Meteo is unreachable. | Planned |
| 5 · Guidance | Forecast-limit helper, weather card, locale strings | S5 shows no full-allowance limit. A low-sun report has a computed limit under 3,000 Wh when usable estimates support it. Reported rain with good sun shows the new local-conditions wording. Other eligible good-sun cases keep the current wording. | Planned |
| 6 · Emergency line | Client/server safety result, response schema and locales | S3 preserves C and High with keep clear → conditional 999 instruction → call caretaker. Sparks and flood-only cases keep the existing two lines. Verify the order before the network request and after the server result arrives. | Planned |

After implementation, run existing backend and frontend tests, the evaluation and safety suites, and the local browser checks. Capture S2, S3 and S5 screenshots in the languages used with fictional or approved inputs. Record whether a fixture reproduces an exact live report or only the supplied excerpts. Rerun S2, S2 with genuine smoke, S3, S5, Rainy days and Sparks on the live site only after separate deployment approval. Report actual files, test results, any remaining gaps and the implemented prompt diff.
