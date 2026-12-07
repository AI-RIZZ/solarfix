---
inclusion: always
---

# SolarFix on Bedrock

SolarFix ports the PartyRock off-grid solar troubleshooting assistant to AWS. It serves residents of Sarawak longhouses using phones, in English, Bahasa Malaysia, and Iban. Use short, plain sentences and put the outcome and next step first. Support reports affecting a single house, an entire longhouse, or another scope.

Preserve these outcome definitions from the [original PartyRock Diagnosis prompt](../../prompts/partyrock/widgets.md#diagnosis).

- `A WORKING NORMALLY daily allowance used up`
- `B WORKING NORMALLY low battery from lack of sun`
- `C LIKELY FAULT technician needed`

The PartyRock prompt also defines `D UNCLEAR technician needed`. The Bedrock draft proposes routing these cases to C with an explicit statement that the cause is uncertain. See the [requirements draft](../specs/solarfix-bedrock/requirements.md#open-decisions-and-inputs) for that approval decision.

For A and B, show the Daily Energy Check against the 3,000 Wh daily allowance and the fixed English message `No technician visit needed` or its localized equivalent. For C, show a technician report and omit the energy check. Ask SolarFix answers follow-up questions within the same safety and privacy rules.
