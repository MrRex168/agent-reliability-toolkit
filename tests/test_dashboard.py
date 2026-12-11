from __future__ import annotations

import pytest

flask = pytest.importorskip("flask")

from agent_reliability.dashboard import create_app
from agent_reliability.history import EvaluationHistory


def report(success: bool = True) -> dict:
    return {
        "task_success": 100.0 if success else 50.0,
        "consistency": 100.0 if success else 0.0,
        "reliability_score": 100.0 if success else 25.0,
        "runs": [
            {
                "test_id": "refund",
                "run_number": 1,
                "success": success,
                "output": "Refunds are available within 30 days." if success else "Unknown",
                "latency_seconds": 0.01,
                "failure_categories": [] if success else [{"category": "OUTPUT_MISMATCH", "severity": "ERROR", "message": "missing expected text"}],
            }
        ],
    }


def test_dashboard_index_and_detail(tmp_path):
    history = EvaluationHistory(tmp_path / "history.db")
    first = history.save(report(), agent="demo-agent", version="1.0")
    second = history.save(report(False), agent="demo-agent", version="1.1")
    app = create_app(tmp_path / "history.db")
    client = app.test_client()

    response = client.get("/")
    assert response.status_code == 200
    assert b"demo-agent" in response.data
    assert b"25.0" in response.data

    response = client.get(f"/evaluation/{second}")
    assert response.status_code == 200
    assert b"OUTPUT_MISMATCH" in response.data

    response = client.get(f"/compare/{first}/{second}")
    assert response.status_code == 400
    assert b"Incompatible reports" in response.data


def test_dashboard_api_and_missing_evaluation(tmp_path):
    history = EvaluationHistory(tmp_path / "history.db")
    record_id = history.save(report(), agent="api-agent")
    app = create_app(tmp_path / "history.db")
    client = app.test_client()

    response = client.get("/api/evaluations")
    assert response.status_code == 200
    assert response.json[0]["id"] == record_id

    response = client.get(f"/api/evaluations/{record_id}")
    assert response.status_code == 200
    assert response.json["reliability_score"] == 100.0

    assert client.get("/evaluation/999").status_code == 404
    assert client.get("/api/evaluations/999").status_code == 404


def test_report_text_is_rendered_as_data(tmp_path):
    history = EvaluationHistory(tmp_path / "history.db")
    payload = "{{ 54 * 677 }}"
    data = report()
    data["runs"][0]["output"] = "<b>unsafe</b>" + payload
    data["runs"][0]["run_number"] = "<script>alert(1)</script>"
    record_id = history.save(data, agent=payload)
    client = create_app(tmp_path / "history.db").test_client()
    for route in ("/", f"/evaluation/{record_id}"):
        response = client.get(route)
        assert response.status_code == 200
        assert payload.encode() in response.data
        assert b"36558" not in response.data
        assert b"<script>" not in response.data
        assert b"<b>unsafe</b>" not in response.data


def test_dashboard_compares_compatible_reports(tmp_path):
    from agent_reliability import evaluate_cases

    class Agent:
        output = "matched"

        def run(self, prompt):
            return self.output

    db = tmp_path / "history.db"
    history = EvaluationHistory(db)
    agent = Agent()
    cases = [{"id": "a", "expected": {"equals": "matched"}}]
    baseline = history.save(evaluate_cases(agent, cases, 1).to_dict())
    agent.output = "mismatch"
    current = history.save(evaluate_cases(agent, cases, 1).to_dict())
    client = create_app(db).test_client()
    response = client.get(f"/compare/{baseline}/{current}")
    assert response.status_code == 200
    assert b"REGRESSION DETECTED" in response.data
