# LangSmith Traces Extractor

This component synchronises LangSmith run history and feedback into Keboola Storage. It wraps the official LangSmith Python SDK, applies project/date filters, and writes two incremental tables (`langsmith_traces.csv` and `langsmith_feedback.csv`) with a fixed schema so downstream transformations remain stable.

## What It Does
- Streams LangSmith runs per project in hourly windows and keeps track of the latest timestamp with Keboola state.
- Normalises tool calls, prompts, outputs, tags, and evaluator feedback into flattened columns for analytics.
- Writes a companion feedback table keyed by `feedback_id` and `run_id`.
- Provides sync actions that list LangSmith projects and validate credentials directly from the UI.

## Prerequisites
- A LangSmith account with an API key that has access to the projects you want to export.
- Keboola project with this component installed.

## Key Configuration Fields
- `#langsmith_api_key` – encrypted LangSmith API token.
- `project_names` – optional async multi-select of project names; leave empty to fetch all accessible projects.
- `date_from` / `date_to` – ISO 8601 timestamps or relative phrases (e.g. `"7 days ago"`). `date_to` defaults to current time.
- `advanced` – nested object with retry controls (`max_retries`).

### Example `config.json` (`parameters` section)
```json
{
  "#langsmith_api_key": "LSK-REDACTED",
  "project_names": [
    "customer-support-prod"
  ],
  "date_from": "2024-05-01",
  "date_to": "now",
  "advanced": {
    "max_retries": 5
  }
}
```

## Outputs
- `langsmith_traces.csv` (incremental, primary key `run_id`)
- `langsmith_feedback.csv` (incremental, composite primary key `feedback_id`, `run_id`)

Each run row includes request/response payloads, tool-call metadata, timestamps, evaluator scores, and extended LangSmith metadata such as `thread_id` and `trace_id`.

## Sync Actions
- `testConnection` – confirms the API key can access LangSmith.
- `listProjects` – returns the list of projects for the multi-select field.

## Local Development
```bash
uv sync
uv run python -m compileall src  # quick syntax check
uv run ruff check 
uv run component.py              # run with data in ./data
```

To lint and run tests inside Docker:
```bash
docker-compose run --rm test
```

## Deployment Notes
- The component writes incremental tables; keep state files between runs to avoid reprocessing.
- Respect LangSmith rate limits by adjusting the `max_retries` setting if you encounter throttling.
