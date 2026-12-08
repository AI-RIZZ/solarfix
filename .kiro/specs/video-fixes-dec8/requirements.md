# Video fixes

- Give the Rainy days example fixed low-sun evidence and preserve the Sparks safety result. Edited examples become ordinary reports. Demos neither request a live forecast nor contribute to area counts.
- Anchor the result's area card to the report district. Name the area and show the existing threshold message. Use the saved area only if the report district is unresolved.
- Resolve missing Iban strings through Malay, then English. Preserve existing Iban and record removed duplicates for translation.
- Register the service worker without the obsolete update button.
- Remove the forecast-only daily quota, keep the API key, and enforce a 5/s rate and a burst of 10. Reuse matching client replies for an hour and display service errors.
