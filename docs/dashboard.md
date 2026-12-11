# Local Web Dashboard

The local dashboard reads saved reports from SQLite.

## Install

```bash
python -m pip install '.[dashboard]'
```

## Populate and launch

From the repository root, run the simulated order-support example and save both results:

```bash
python -m agent_reliability.cli eval examples/support_cases.yaml --runs 8 --json baseline.json
python -m agent_reliability.cli eval examples/support_cases.yaml --runs 8 \
  --agent examples.support_agent:improved --json current.json --baseline baseline.json
agent-reliability history save baseline.json --agent order-support --version baseline
agent-reliability history save current.json --agent order-support --version improved
agent-reliability dashboard
```

Open `http://127.0.0.1:5000` locally. The dashboard reads `.agent-reliability/history.db` by default. Use the baseline and current IDs printed by the save commands in `/compare/<baseline_id>/<current_id>`. Historical reports remain viewable, and incompatible reports are identified on the comparison page.

Use another database, host, or port when needed:

```bash
agent-reliability dashboard --db path/to/history.db --host 127.0.0.1 --port 5000
```

## What it provides

- Latest reliability, task-success, consistency, and evaluation counts
- Reliability trend across recent evaluations
- Evaluation history with agent/version metadata
- Run-level results and outputs
- Failure-category breakdown
- Baseline vs current evaluation comparison
- JSON API endpoints for simple integrations

Endpoints:

- `/` — dashboard
- `/evaluation/<id>` — evaluation details
- `/compare/<baseline_id>/<current_id>` — regression comparison
- `/api/evaluations` — historical evaluation summaries
- `/api/evaluations/<id>` — full stored report

Keep the dashboard on loopback for local use. It has no authentication and exposes saved reports and outputs over HTTP. The same SQLite database used by the CLI is the source of truth.

## Workflow

```text
Agent → Evaluation → SQLite History → Dashboard → Compare → Improve
```
