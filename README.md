# SolarFix

SolarFix is a phone-friendly local preview of the PartyRock assistant for off-grid solar systems in Sarawak longhouses. It runs with fixture responses and needs no AWS credentials.

## Run the preview

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and Node.js 24 or later. From the repository root, run the following commands.

```powershell
uv sync --locked --project src
npm ci --prefix web
npm run build --prefix web
uv run --project src python -m solarfix.local
```

Open [http://127.0.0.1:8765/](http://127.0.0.1:8765/). Choose **Rainy days**, then **Get assessment**. The result is B with 3,470 Wh, or 115.7% of the daily allowance. Ask “How much energy was used?” in chat. The **Sparks** demo returns C, High, a technician report, and fixed safety messages.

This Windows workspace also has a local virtual environment. Once the web app is built, `src\.venv\Scripts\python.exe -m solarfix.local` runs the same preview. The optional `--port` flag selects another loopback port.

The danger and privacy checks run on every report. Fixture assessments cover the supplied scenarios. A report outside those scenarios shows the preview fallback. Photos can be resized and attached for preview testing. The server validates the file and excludes it from fixture inference and durable storage. Case history is in memory and expires after 24 hours or when the server restarts. Safety text and multilingual phrase lists are preview drafts that require native-speaker review before resident use.

## Verify the preview

```powershell
uv run --project src python -m pytest tests
npm test --prefix web
uv run --project src python -m evals.run --write-report
uv run --project src python -m evals.run --suite red-team --write-report
```

The verified suites and their scope are in [local smoke](evals/reports/local-smoke.md) and [local red-team](evals/reports/local-red-team.md). The agent-scoped Kiro profiles and hooks use the current v1 configuration format. Check the signed-in Kiro profile's model picker for Claude Sonnet 5.5 and Haiku 5.5 before running the configured roles. AWS hosting and live inference are tracked in [the task plan](.kiro/specs/solarfix-bedrock/tasks.md).

## Banner

The [static banner](web/public/longhouse.webp) was generated with the built-in image tool from the original SolarFix brief. The final prompt asked for a wide, softly painterly travel-poster illustration of a traditional Sarawak longhouse with a blue solar-panel roof, centered beside a quiet river with palms and misty rainforest hills under a golden sky, in olive, pine green, yellow, and cream. The artwork contains no people or lettering.
