# Photo fixes design

Use the same equipment definition in both Bedrock prompts. Keep the text-only retry inside the assessment before updating case findings. Store omission keys on the case so clarifications retain the notice and the report can render the localized Photo line. Extend only the response message-key enum.

The urgent photo endpoint returns the existing unrelated sentinel or the existing error envelope. The client updates the Photo line on the current urgent result for either an unrelated sentinel or a failed request.

The opt-in check uses the application's assessment pipeline, a Bedrock provider and an in-memory case store. Put JPG, PNG or WebP fixtures in `tests/fixtures/photos/`. Use the stems `battery-bank`, `corroded-terminal`, `controller-screen`, `food` or `landscape`, and `injection` to enable the matching assertions. The check uses one text-only baseline if an `injection` fixture is present. Its exit status reflects the assertions, and its output contains only the filename, route, photo handling outcome, full-result flag and observation count.
