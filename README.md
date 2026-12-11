# AI Agent Reliability Toolkit

**Your AI agent passed the demo. But will it pass 100 runs?**

Test AI agents repeatedly, expose intermittent failures, understand why they fail, compare versions, and catch regressions **before production**.

[![Tests](https://github.com/MrRex168/agent-reliability-toolkit/actions/workflows/test.yml/badge.svg)](https://github.com/MrRex168/agent-reliability-toolkit/actions/workflows/test.yml)

```text
Run repeatedly → Measure reliability → Diagnose failures → Compare versions → Block regressions
```

### What you get

- **Repeated agent evaluation** — catch failures a one-off demo hides
- **Reliability + consistency scoring** — turn stochastic behavior into measurable signals
- **Failure diagnostics** — classify output, structured-data, tool, and execution failures
- **Regression gates** — fail CI when an agent gets worse
- **Local dashboard + history** — see reliability trends across agent versions
- **Agent-stack friendly** — LangChain, LangGraph, MCP traces, OpenTelemetry, and provider-agnostic LLM judging

**Local-first. Open source. No cloud account required.**

### Common use cases

- AI agent evaluation before production
- LLM agent regression testing in CI/CD
- LangChain and LangGraph agent testing
- MCP tool-call and argument validation
- Repeated-run reliability testing for stochastic agents
- Comparing agent versions, prompts, models, and workflows

![AI Agent Reliability Toolkit dashboard](docs/images/dashboard.png)

## Why this exists

A successful demo does not prove an agent is reliable.

Agents can fail intermittently, choose the wrong tool, send incorrect arguments, return malformed output, or get worse after a code/model change. This toolkit makes those failures measurable and repeatable.

```text
Test cases → Agent → Repeated runs → Assertions → Failure analysis → Regression gate
```

## Run the local demo

Requires Python 3.10 or newer. The sample is a simulated order-support agent backed by a read-only fixture. It uses no model, API key, or external service.

```bash
git clone https://github.com/MrRex168/agent-reliability-toolkit.git
cd agent-reliability-toolkit
python -m venv .venv
source .venv/bin/activate
python -m pip install '.[dashboard]'
python -m agent_reliability.cli eval examples/support_cases.yaml --runs 8 --json baseline.json
python -m agent_reliability.cli eval examples/support_cases.yaml --runs 8 \
  --agent examples.support_agent:improved --json current.json --baseline baseline.json
```

| Simulated version | Shipped order | Pending order | Overall success / reliability | Consistency |
|---|---:|---:|---:|---:|
| Baseline | 6/8 | 6/8 | 75% | 0% |
| Improved | 8/8 | 8/8 | 100% | 100% |

Every fourth lookup per order in the baseline uses the wrong ID. The report exposes both the incorrect tool argument and the incorrect structured response. The improved version passes the regression gate. To exercise the failing gate, compare the default agent against the improved report:

```bash
python -m agent_reliability.cli eval examples/support_cases.yaml --runs 8 --baseline current.json
```

This command exits with status 1 and identifies both case regressions.

### View the reports in the dashboard

```bash
agent-reliability history save baseline.json --agent order-support --version baseline
agent-reliability history save current.json --agent order-support --version improved
agent-reliability dashboard
```

Open `http://127.0.0.1:5000` locally. With a fresh history database, use `/compare/1/2` to see the comparison. Otherwise use the IDs printed by the save commands. See [dashboard documentation](docs/dashboard.md).

## What it checks

- **Task success** — did the agent satisfy the expected outcome?
- **Consistency** — does it keep passing across repeated runs?
- **Text output** — required phrases, regex patterns, and exact values
- **Structured output** — required keys and exact JSON/object values
- **Semantic quality** — provider-agnostic LLM-as-a-judge scoring
- **Tool calls** — expected tools, arguments, call order, and failed executions
- **MCP traces** — normalize MCP-style calls without forcing an MCP SDK dependency
- **Failure classification** — actionable categories for output, tools, and agent errors
- **Latency** — average execution time
- **OpenTelemetry** — optional execution spans and evaluation attributes
- **Regression detection** — compare a new evaluation against a baseline
- **Evaluation history** — local SQLite storage with agent/version metadata
- **CI quality gates** — fail CI when reliability drops beyond an allowed threshold
- **Framework adapters** — LangChain, LangGraph, and generic MCP traces
- **JSON export** — machine-readable reports for CI and custom tooling

## Connect your own agent

From the directory where you will run the evaluation, create `my_agent.py`:

```python
class MyAgent:
    def run(self, prompt: str):
        return "Hello! How can I help?"


agent = MyAgent()
```

Replace the example response with a call to your agent. Expose a synchronous `run(prompt)` method and return a string, a JSON-compatible value, or a `ToolTrace`. Use a dictionary for structured objects. Create `cases.yaml` alongside the module:

```yaml
agent: my_agent:agent
cases:
  - id: greeting
    input: "Say hello"
    expected:
      contains: ["hello"]
```

```bash
python -m agent_reliability.cli eval cases.yaml --runs 10 --json report.json
```

Run the module command from your project directory so Python can import `my_agent` and the bundled examples. The `agent-reliability` executable also works when the specified agent module is installed or otherwise importable. The CLI reports per-case success and categorized diagnostics. Use unique case IDs and at least one supported assertion per case. Only load agent modules and test configuration you trust because importing an agent executes its module code.

The runner invokes the same agent instance sequentially. Reset conversation state or create a fresh underlying session in your adapter when you need independent trials. Wrap async agents behind a synchronous adapter. The toolkit has no built-in timeouts or side-effect isolation. Use mocks or a sandbox, avoid production credentials and write-enabled tools, and treat exported output and diagnostics as potentially sensitive.

## Regression testing

Generate both reports with the same case IDs, prompts, assertions, and number of runs. Keep the same judge and evaluator configuration when comparing agent versions. The report fingerprints case definitions and cannot detect changes to external models, tools, fixtures, or evaluator implementations.

The gate checks overall and per-case success. `--threshold` sets the maximum allowed drop in percentage points from 0 to 100. The CLI exits with status 1 on a detected regression and status 2 on an invalid or incompatible comparison. Additional and fewer failures are summed from net failed-run changes per case, which lets opposing changes remain visible.

Existing v1.0.x reports, including `examples/baseline.json`, remain readable in history and the dashboard. Regenerate baselines with v1.1.0 before comparing them. The earlier reports use a different score and lack case fingerprints.

## Evaluation history

Store reports locally in SQLite. No database server is required.

```bash
agent-reliability history save report.json --agent my-agent --version 1.2.0
agent-reliability history list
agent-reliability history show 1
agent-reliability history compare 1 2
agent-reliability history delete 1
```

Default database: `.agent-reliability/history.db`.

Python API:

```python
from agent_reliability import EvaluationHistory

history = EvaluationHistory("history.db")
evaluation_id = history.save(report, agent="my-agent", version="1.2.0")
records = history.list()
full_report = history.get(evaluation_id)
```

## Framework adapters

### LangChain

If your agent or runnable exposes `invoke()`, wrap it without making LangChain a dependency of the toolkit:

```python
from agent_reliability import LangChainAdapter, evaluate_cases

agent = LangChainAdapter(my_langchain_agent)
report = evaluate_cases(agent, cases, runs_per_test=20)
```

### LangGraph

Compiled LangGraph workflows can use the same evaluation engine:

```python
from agent_reliability import LangGraphAdapter, evaluate_cases

agent = LangGraphAdapter(my_graph)
report = evaluate_cases(agent, cases, runs_per_test=20)
```

For custom graph state, provide `input_builder` and `output_parser`. LangChain and LangGraph adapters normalize inputs and outputs. Supply a parser that returns a `ToolTrace` from records your application collects to enable tool assertions.

### MCP

`MCPTraceAdapter` converts common MCP-style tool-call records into the toolkit's normalized `ToolTrace` / `ToolCall` model. The core package does not require an MCP SDK.

```python
from agent_reliability import MCPTraceAdapter, evaluate_cases

agent = MCPTraceAdapter(run_mcp)
report = evaluate_cases(agent, cases, runs_per_test=20)
```

## Tool-call evaluation

Define expected calls in YAML:

```yaml
expected:
  tool_calls:
    - name: get_order
      arguments:
        order_id: "1234"
  tool_call_mode: exact
```

Tool assertions require an explicit `ToolTrace`. Use `ToolRecorder` to record calls made through its wrapper, or normalize traces your application already collects. `tool_names` requires each listed name anywhere in the trace. `tool_calls` defaults to `contains` and matches an ordered subsequence of distinct calls. `exact` additionally requires the same call count and positions. Each listed argument must be present and equal to the expected value, including explicit null, and extra argument keys are allowed. Failed calls in a supplied trace fail the run.

## Regex evaluation

```yaml
expected:
  regex:
    - "order \\d+ is shipped\\.?"
```

Patterns are matched case-insensitively with multiline support. Invalid patterns are rejected during case validation before the agent runs.

## LLM-as-a-judge

Bring your own model/provider. Configure the judge through the Python API. A judge assertion without a configured judge fails, including in the default CLI. Judge calls can add latency, cost, and variability, and may send agent output to the configured provider. Pin the model and criteria for version comparisons.

```python
from agent_reliability import BasicEvaluator, LLMJudgeEvaluator, evaluate_cases

class MyJudge:
    def judge(self, output, input_text, criteria):
        return 0.92, "The response directly answers the question."

evaluator = BasicEvaluator(LLMJudgeEvaluator(MyJudge()))
report = evaluate_cases(agent, cases, runs_per_test=10, evaluator=evaluator)
```

## OpenTelemetry

Install the optional integration:

```bash
pip install -e '.[otel]'
```

```python
from agent_reliability import instrument_agent

agent = instrument_agent(my_agent, service_name="my-agent")
result = agent.run("Where is order 1234?")
```

The toolkit stays backend-neutral and records namespaced `agent_reliability.*` attributes. Use your existing OpenTelemetry collector/backend for export.

## Failure analysis

Failures are classified automatically so you can see *why* an agent failed, not only that it failed.

| Category | Meaning |
|---|---|
| `AGENT_ERROR` | The agent raised an exception |
| `EVALUATOR_ERROR` | An evaluator could not complete an assertion |
| `JUDGE_MISMATCH` | The judge score fell below its threshold |
| `MISSING_TOOL_TRACE` | A tool assertion had no execution trace |
| `OUTPUT_MISMATCH` | Text or exact output did not match |
| `STRUCTURED_OUTPUT_ERROR` | JSON/object structure did not match |
| `TOOL_SELECTION_ERROR` | The wrong or missing tool was selected |
| `TOOL_ARGUMENT_ERROR` | A tool received an unexpected argument value |
| `TOOL_EXECUTION_ERROR` | A tool invocation failed |
| `UNKNOWN` | Failure did not match a known category |

## Reliability score

v1.1.0 reports use `scoring_version: 2`.

- **Reliability score and task success** are both successful runs divided by total runs, on a 0–100 scale. An agent that fails every run scores zero.
- **Consistency** is the percentage of test cases whose runs all had the same pass/fail outcome. Both all-pass and all-fail cases count as consistent. With one run per case this is always 100%. The gate reports consistency for context and gates on success rates.

## Architecture

```text
                 ┌──────────────────┐
                 │    Your Agent    │
                 └────────┬─────────┘
                          │
                 ┌────────▼─────────┐
                 │ Framework / MCP  │
                 │    Adapters      │
                 └────────┬─────────┘
                          │
                 ┌────────▼─────────┐
                 │ Repeated Tests   │
                 │ + Evaluators     │
                 └────────┬─────────┘
                          │
              ┌───────────▼───────────┐
              │ Failure Classification│
              └───────────┬───────────┘
                          │
          ┌───────────────▼────────────────┐
          │ Reports / History / Dashboard  │
          └───────────────┬────────────────┘
                          │
                 ┌────────▼─────────┐
                 │ Regression Gate  │
                 └──────────────────┘
```

## Design principles

- **Local-first** — no cloud account required.
- **Dependency-minimal** — integrations are optional.
- **Provider-agnostic** — bring your own LLM, framework, and observability backend.
- **Actionable failures** — explain what went wrong.
- **Repeatability** — reliability requires repeated execution, not one demo run.
- **CI-friendly** — JSON reports and non-zero regression exits fit existing pipelines.

## Roadmap

### v1.0 ✓ — Open Source Launch Release

- Repeated agent evaluation
- Structured, regex, semantic, and tool-call evaluation
- MCP trace support
- Failure classification
- Regression testing and CI gates
- OpenTelemetry integration
- SQLite evaluation history
- Historical comparison
- Local web dashboard
- LangChain and LangGraph adapters
- Deterministic unreliable-agent demo
- Developer documentation and contribution workflow

### Next — Validation

- Gather developer feedback and real-world evaluation cases
- Measure GitHub stars, installs, forks, and repeat usage
- Identify the most valuable workflows
- Prioritize the smallest high-demand hosted feature

### Future — Hosted platform

- Hosted evaluation workspace
- Team/project management
- Cloud evaluation history
- Automated agent monitoring
- Usage-based and team plans

The hosted roadmap will be driven by open-source usage rather than built speculatively.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for development setup, testing, and design guidelines.

Bug reports and feature requests can be submitted through the GitHub issue templates.

## License

MIT License. See `LICENSE`.
