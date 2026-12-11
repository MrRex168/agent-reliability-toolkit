import json
import shutil
import subprocess
import sys
from pathlib import Path

from agent_reliability import create_app


def cli(workdir, *args):
    return subprocess.run(
        [sys.executable, "-m", "agent_reliability.cli", *args],
        cwd=workdir, capture_output=True, text=True, check=False,
    )


def test_documented_support_workflow(tmp_path):
    examples = Path(__file__).resolve().parents[1] / "examples"
    shutil.copytree(examples, tmp_path / "examples", ignore=shutil.ignore_patterns("__pycache__"))
    suite = "examples/support_cases.yaml"
    baseline = cli(tmp_path, "eval", suite, "--runs", "8", "--json", "baseline.json")
    assert baseline.returncode == 0, baseline.stderr
    assert "shipped-order: 6/8 (75.0%)" in baseline.stdout
    assert "TOOL_ARGUMENT_ERROR" in baseline.stdout
    assert "STRUCTURED_OUTPUT_ERROR" in baseline.stdout

    improved = cli(tmp_path, "eval", suite, "--runs", "8", "--agent",
                   "examples.support_agent:improved", "--json", "current.json",
                   "--baseline", "baseline.json")
    assert improved.returncode == 0, improved.stderr
    assert "Regression Check: PASS" in improved.stdout
    current_report = json.loads((tmp_path / "current.json").read_text())
    assert current_report["successful"] == current_report["total_runs"] == 16

    worse = cli(tmp_path, "eval", suite, "--runs", "8", "--baseline", "current.json")
    assert worse.returncode == 1
    assert "Regression Check: FAIL" in worse.stdout

    for name in ("baseline", "current"):
        saved = cli(tmp_path, "history", "save", f"{name}.json", "--agent", "order-support",
                    "--version", name)
        assert saved.returncode == 0, saved.stderr
    client = create_app(tmp_path / ".agent-reliability/history.db").test_client()
    assert b"order-support" in client.get("/").data
    assert client.get("/api/evaluations/2").json["reliability_score"] == 100
    assert b"PASS" in client.get("/compare/1/2").data


def test_local_user_agent_and_legacy_baseline_error(tmp_path):
    examples = Path(__file__).resolve().parents[1] / "examples"
    shutil.copyfile(examples / "baseline.json", tmp_path / "legacy.json")
    (tmp_path / "my_agent.py").write_text(
        'class Agent:\n    def run(self, prompt):\n        return "hello"\nagent = Agent()\n'
    )
    (tmp_path / "cases.yaml").write_text(
        'agent: my_agent:agent\ncases:\n  - id: greeting\n    input: Say hello\n'
        '    expected:\n      contains: [hello]\n'
    )
    result = cli(tmp_path, "eval", "cases.yaml", "--runs", "1", "--json", "local.json")
    assert result.returncode == 0, result.stderr
    assert json.loads((tmp_path / "local.json").read_text())["reliability_score"] == 100

    result = cli(tmp_path, "eval", "cases.yaml", "--runs", "1", "--baseline", "legacy.json")
    assert result.returncode == 2
    assert "regenerate the baseline" in result.stderr
    assert "Traceback" not in result.stderr
    saved = cli(tmp_path, "history", "save", "legacy.json")
    assert saved.returncode == 0, saved.stderr
    shown = cli(tmp_path, "history", "show", "1")
    assert json.loads(shown.stdout) == json.loads((tmp_path / "legacy.json").read_text())
