---
inclusion: always
---

# Privacy

- Ask for the longhouse or village and the scope of the power problem. Omit fields for names, identification numbers, and personal contact details.
- Mask MyKad numbers matching `\d{6}-\d{2}-\d{4}`, Malaysian phone numbers, and email addresses before any model call or logging. Cover reports, follow-up questions, case context, and tool data passed to the model. Keep raw input and personal data out of logs, including exception paths.
- Resize photos on the phone. Strip identifying metadata and screen for visible personal information before sending any image to a model. Allow the report to proceed without the photo if it cannot be sanitized. Keep photo bytes out of durable storage.
- Retain only non-personal, sanitized case and chat data in DynamoDB. Use opaque, case-scoped identifiers and avoid device fingerprinting. Apply a 24-hour expiry to chat history, exclude expired items from reads, and send at most the latest six turns to the model.
- Verify masking with synthetic identifiers and captured model requests and logs. Keep real personal data out of evaluation fixtures and reports.
