# Assessment cards

## Audit and comparison

The December 8 release added deterministic triage, weather fallback, the energy breakdown, and the smoke instruction. Keep those rules, the supplied report text, and caretaker share text. Rainy days currently receives a battery verdict when the live weather warrants it. The low-sun layout test will use recorded low-sun weather.

The right column has an Assessment section containing the live status, results, retry and share controls, and caretaker actions. Ask SolarFix is already a separate card and the input requires a case session. The renderer builds the outcome, next actions, cause, weather, energy, and report table. Move and group the existing parts, keeping the report table and share format intact.

Diagnosis already supplies message keys, weather history, the reported weather category, prior input stored with the case, and the energy check. The brief adds model evidence, contact configuration, and a thresholded summary using the existing Around me response. Derive weather and energy evidence from their source fields. There is no mockup image in the supplied attachment, so use the written card order, dimensions, and existing styles.

## Implementation

- Add optional bounded, localized evidence to the assessment contract. Filter entries independently and keep up to two safe bullets. Retain the existing code-built likely cause and technician guidance.
- On safety results put the existing action card immediately below Assessment. Put other outcome headers first and make the yellow guidance conditional on the absence of a safety alert.
- Use an existing area selection and aggregate window. Show category-specific counts of at least three. Existing demo data can populate the card without any request or sharing consent.
- Add official contact details to the static configuration. Keep caretaker controls first, then copy, the SEB phone and portal, and the full report expander. Put SEB contacts into a help expander for no-fault outcomes.
- Test the existing exact-text contracts and exercise six screenshot views locally. Check the literal tel URI and link attributes in automation. Dialing on physical devices requires access to those devices.
