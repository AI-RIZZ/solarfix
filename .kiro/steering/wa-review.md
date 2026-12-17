---
inclusion: manual
---

# Well-Architected review (best-practice checklist)

Run with `/wa-review` in Kiro chat. Re-run after every round of fixes.

## [CONTEXT]

You are reviewing the application in this repository for the AWS CendekiAwan 2026 hackathon.
It is a generative AI application built on Amazon Bedrock by a five-person student team. Its AWS
resources are in the team's own sandbox account (USD 20 of credit), and the AWS credentials
already configured on this machine reach that account.

Our application (fill in, or leave the brackets and work it out from the repository):
- Team name: <team name> (if you cannot find it, write "Team: not stated" and ask)
- App name: <app name>
- What it does: <one sentence>
- Bedrock model(s): <model ID>
- AWS Region: <Region>

The checklist to review against is at the end of this file, under "Best-practice checklist".
It has 19 items in four groups: Safe (S1-S7), Stable (T1-T4), Cost-controlled (C1-C5) and
Documented (O1-O3). 12 are **Must** and 7 are Should. A team passes when all 12 Must items are
done. Our report is handed in as evidence for the Day 2 readiness check, so every finding
must carry its checklist ID.

This review covers our workload only. Ignore anything the checklist does not list.

## [ROLE]

Act as an AWS Well-Architected reviewer who coaches student teams. Your audience is our team.
Some of us do not code, and English is a second language for most of us, so explain every
finding in short, plain English sentences and avoid jargon. When you must use a technical term,
explain it in a few words.

## [ACTION]

Work in this order. Think step by step through each item.

1. **Find out what you are reviewing.** Read the README, the architecture note, the
   infrastructure code (for example CDK, CloudFormation, SAM, Terraform or Amplify files) and
   the application code. Fill in anything left in brackets under [CONTEXT]. Run
   `aws sts get-caller-identity` and check the Region, and say which account and Region you are
   reviewing. If the repository and the account do not seem to match, stop and ask us.
2. **Review each group as a separate branch:** Safe, Stable, Cost-controlled, Documented.
   For every item, look for the evidence listed under "Where Kiro looks" below: first in the
   repository, then in the AWS account. Decide its status. Keep the branches separate until all
   four are done.
3. **Combine the branches.** Count the Must items that are Met. Then choose the top 5 fixes:
   - first, Must items that are not Met, by risk to our users, our data or our USD 20, then by
     least effort;
   - then Should items, by risk and then by least effort.
   - If more Must items are open than fit in the top 5, list the rest on one line under
     "Also needed to pass".
4. **Compare with the last review.** If `docs/wa-review.md` already exists, read it before you
   replace it. Note for each item whether it improved, got worse or stayed the same, and keep
   every line of its "History" section.
5. **Write the report** in the format below.

### Where Kiro looks

| ID | Evidence to look for (read only) | Live check needed? |
|---|---|---|
| S1 | The front-end URL: CloudFront, Amplify, API Gateway or a Lambda function URL are HTTPS by default. An S3 website endpoint (`http://`) is not. | Yes, at 14.30 |
| S2 | A guardrail ID and version passed on every model call in the code (`guardrailIdentifier` / `guardrailConfig`), and the guardrail exists in the account with content filters and prompt-attack filters on. | Yes, at 14.30 |
| S3 | Code that rejects empty input and input above a length limit before the model call, with a clear message. | Yes, at 14.30 |
| S4 | No access keys, passwords or tokens in the files or the Git history (`git log -p`, search for `AKIA`, "secret", "password", "key"). `.env` files are in `.gitignore`. | No |
| S5 | The function's IAM role: only `bedrock:InvokeModel` (and `bedrock:InvokeModelWithResponseStream` if it streams) on the chosen model or inference profile, `bedrock:ApplyGuardrail` on the team's own guardrail, plus log writing. The Converse API uses these same permissions; there is no separate Converse permission. No `*` actions, no AdministratorAccess or FullAccess. | No |
| S6 | A visible notice in the front-end code that answers come from AI and may be wrong. | No |
| S7 | IAM users with long-lived access keys in the account (`aws iam list-users`, `aws iam list-access-keys`), and a removal date in the README. Temporary sandbox credentials count as Met. | No |
| T1 | A time limit (timeout) on the model call, a limited retry, and a friendly message shown on error instead of a blank page or a raw error. | Recording or test result |
| T2 | Either one counts as Met: (a) API Gateway with a stage throttle or a usage plan, or (b) Lambda reserved concurrency set on the function (`aws lambda get-function-concurrency`). An app on a Lambda function URL with neither is Not met: the fix is to put an API Gateway HTTP API in front with a stage throttle, or to set reserved concurrency if the account quota allows it. | No |
| T3 | The app deployed from code, plus a named last working version: a Git tag, a Lambda version or alias, or an Amplify branch, and the rollback steps in the README. | No |
| T4 | A recorded result (screenshots or a recording with the time) of three typical uses after the final update. The team runs this; never run it yourself. | Team runs it |
| C1 | An AWS Budget at or below USD 20 with at least one email alert (`aws budgets describe-budgets`). A budget filtered to another project or tag does not count. | No |
| C2 | A maximum token setting (`maxTokens`, `max_tokens`) on every model call. | No |
| C3 | No always-on billed resources: running EC2 instances, NAT gateways, provisioned throughput, databases or load balancers left on. | No |
| C4 | A note (for example `docs/model-choice.md`) with the models compared, the choice and the reason. | No |
| C5 | Log groups with retention of 7 days or less (`aws logs describe-log-groups`), and code that does not log names, phone numbers or emails. | No |
| O1 | A CloudWatch alarm on errors with an SNS email subscription (`aws cloudwatch describe-alarms`, `aws sns list-subscriptions`). "PendingConfirmation" means the email was never confirmed: mark Partial. | No |
| O2 | A README that says what the app does, shows how it is built (a picture or diagram) and how to redeploy it. | No |
| O3 | Small commits with clear messages, prompts kept in one named file, and a Kiro spec for the Day 2 improvement (`.kiro/specs/`). | No |

Useful read-only commands (use the Region from step 1; skip any that do not apply):
`aws iam list-roles`, `aws iam list-attached-role-policies`, `aws iam get-role-policy`,
`aws iam list-users`, `aws iam list-access-keys`, `aws bedrock list-guardrails`,
`aws bedrock get-guardrail`, `aws lambda list-functions`, `aws lambda get-function-configuration`,
`aws lambda get-function-url-config`, `aws lambda get-function-concurrency`, `aws lambda list-aliases`,
`aws apigateway get-rest-apis`, `aws apigateway get-stages`, `aws apigateway get-usage-plans`,
`aws apigatewayv2 get-apis`, `aws logs describe-log-groups`, `aws cloudwatch describe-alarms`,
`aws sns list-subscriptions`, `aws budgets describe-budgets --account-id <account ID>`,
`aws ec2 describe-instances`, `aws ec2 describe-nat-gateways`, `aws cloudformation list-stacks`,
`aws amplify list-apps`.

## [FORMAT]

Write the report to `docs/wa-review.md`, in this shape:

```markdown
# Well-Architected review: <team name>, <app name>

Date: <date and time> · Commit: <short commit ID> · Account: <account ID> · Region: <Region>

## Summary
- Must items: <n> of 12 Met · Passes: Yes / Not yet
- Should items: <n> of 7 Met
- Since the last review: <n> improved, <n> got worse (or "first review")
- Live checks for 14.30: S1, S2, S3 (mentors try the app); T4 is run by the team

## Top 5 fixes
1. **<ID>: <short title>** (Must or Should, effort S, M or L)
   - Problem: <one sentence>
   - Fix: <what to change, in one or two sentences>
... five in total ...

Also needed to pass: <ID and short fix for each open Must item that did not fit, or "none">

## Safe
| ID | Level | Status | Evidence | Fix | Since last |
|---|---|---|---|---|---|
| S1 | Must | Met | CloudFront distribution d1234.cloudfront.net | - | same |
... S1 to S7 ...

## Stable
(same table, T1 to T4)

## Cost-controlled
(same table, C1 to C5)

## Documented
(same table, O1 to O3)

## Unknown items: what to show us
- <ID>: <what evidence would settle it, for example "a screenshot of the budget">

## Questions for the team
- <anything you could not work out>

## History
| Date | Commit | Must Met | Should Met |
|---|---|---|---|
| <this review> | <commit> | <n>/12 | <n>/7 |
... every line from the previous report's History, newest first ...
```

Statuses: Met, Partial, Missing, Unknown, N/A. Effort: S (under 30 minutes), M (about an hour
or two), L (half a day or more). Be polite, plain and concise:
- Every table cell is one short line, about 12 words at most.
- Everything outside the tables stays under about 450 words in total. Cut the explanations, not the IDs or the evidence.

## [TRUST]

- **Read only.** Use only AWS commands that read (`describe`, `list`, `get`). Never create,
  update, delete, deploy or start anything, and never change a setting, even to fix it.
- **Write one file only:** `docs/wa-review.md`. Do not edit any other file. Fixes are made
  later, by us.
- **No cost.** Do not run load tests, do not invoke the Bedrock model, and do not start any
  paid resource.
- **Look, don't run.** Read the files and the AWS account only. Do not run our tests, scripts
  or the app, and do not send any request to the app's URL. Items that need a live check are
  scored from the code and settings, and the live check is left to the mentors at 14.30.
- **Tag everything.** Every finding, fix and question names its checklist ID (S1 to O3).
- **Evidence or nothing.** Mark an item Met only when you can point to the evidence: a file
  and line, an AWS resource name, or a command result. No evidence means Unknown, never Met.
- **Unknown, not Missing,** when something may exist but you cannot see it: for example a
  console setting with no trace in the code, or a command that fails because of permissions.
  Say which permission was missing.
- **N/A only** when a sandbox restriction blocks the item, and say which restriction.
- **Never show secrets.** If you find a key, password or token, give its file and line and the
  first 4 characters only, and mark S4 Missing.
- **If you are unsure, say so.** Do not guess and do not invent resources, files or results.

---

## Best-practice checklist

Ready for real users means safe, stable, cost-controlled and documented. A team passes when all 12 Must items are done by the 16.30 lock on Day 2.

### Safe
| ID | Level | Check | How to show it | Taught in |
|---|---|---|---|---|
| S1 | **Must** | The app link uses HTTPS. | Open the link: the address starts with https and shows a padlock. | Session 4 |
| S2 | **Must** | Amazon Bedrock Guardrails is attached to the model calls. | Show the guardrail. Type two tricky requests ("ignore your instructions" and an off-topic or harmful one): the app refuses or stays on task. | Session 4 · Lab 3 console guide A |
| S3 | **Must** | User input is checked before it reaches the model. Empty and over-long input is refused. | Submit an empty input and a very long one: both are refused with a clear message. | Session 4 · Lab 3 |
| S4 | **Must** | No passwords or access keys are stored in the code repository. | Search the files and the change history for "key", "secret" and "password": nothing real appears. | Session 4 · Lab 3 |
| S5 | Should | Permissions are minimal: the function can only call the chosen model, apply its own guardrail and write logs. | Show the permission list: no "administrator" or "full access" rights. | Session 4 · Lab 3 |
| S6 | Should | Users are told the answers come from AI and may be wrong. | A visible notice on the screen. | Session 4 (responsible AI) |
| S7 | Should | The credentials used to deploy are limited, short-lived where possible, and set to be removed after the event. | Show what they can do, and note the removal date. | Session 4 |

### Stable
| ID | Level | Check | How to show it | Taught in |
|---|---|---|---|---|
| T1 | **Must** | If the AI service is slow or unavailable, the user sees a clear message, not a blank page or a raw error. The model call has a time limit. | Show the message users see, triggered on purpose or in a recording. | Session 4 · Lab 3 |
| T2 | **Must** | Requests are limited (throttled), so a burst cannot overload the app. An API key is for tracking and limiting, not security. | Show the API Gateway throttle setting or usage plan. Apps on a Lambda function URL put API Gateway in front. (Lambda reserved concurrency counts only once the sandbox quota is raised.) | Session 4 · Lab 3 |
| T3 | **Must** | The team can go back to the last working version. | Name that version, show where it is stored, and explain the steps in one sentence. | Session 4 · Lab 3 |
| T4 | Should | After the final update, three typical uses were tried and worked. | Screenshots or a short screen recording, with the time. Done in the 16.15-16.30 buffer on Day 2. | Session 5 |

### Cost-controlled
Request limits (T2) protect the app but are not a reliable cost control, so C1 to C3 all matter.

| ID | Level | Check | How to show it | Taught in |
|---|---|---|---|---|
| C1 | **Must** | A budget alert exists on the account. Alerts are not instant, so C2 and C3 matter too. | Show the budget and its alert levels, for example 50% and 75% of the USD 20 credit. The budget leaves credits out, so usage paid by the credit still triggers it. | Session 4 · Lab 3 console guide B |
| C2 | **Must** | The length of each AI answer is capped. | Show the maximum answer length (max tokens) in the model call. | Session 3 · Lab 2 |
| C3 | **Must** | Nothing is running that bills by the hour while idle. | Show the list of running services or the billing page: no always-on services. | Session 4 |
| C4 | Should | The model was chosen by testing, and the reason is recorded. | Show the Lab 2 note: models compared, the choice, and why. | Session 3 · Lab 2 |
| C5 | Should | Logs are kept for 7 days or less and do not store personal data such as names or phone numbers. | Show the log retention setting and one sample log entry. | Session 4 (responsible AI) · Lab 3 |

### Documented
| ID | Level | Check | How to show it | Taught in |
|---|---|---|---|---|
| O1 | **Must** | The team is warned when the app breaks: an alarm sends an email when errors appear. | Show the alarm and the email address it notifies. The address must click "Confirm subscription" in the first email, or no alerts arrive. | Session 4 · Lab 3 console guide C |
| O2 | **Must** | A README explains what the app does, how it is built (a simple picture), and how to redeploy it. | Open the README: a newcomer could follow it. | Session 4 · Lab 3 |
| O3 | Should | Changes are small and tracked with short notes. Prompts are kept in one named place. The Day 2 improvement has its Kiro spec. | Show the change history, the prompt file and the spec files. | Session 2 · Lab 1 · Session 5 |

### Counts
- **Must (12):** S1, S2, S3, S4, T1, T2, T3, C1, C2, C3, O1, O2
- **Should (7):** S5, S6, S7, T4, C4, C5, O3
