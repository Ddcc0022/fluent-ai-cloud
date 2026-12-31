from __future__ import annotations

import json

from typer.testing import CliRunner

from ai_corpus.cli import app as ai_app
from curriculum.cli import app as curriculum_app


def test_curriculum_cli_contract_and_blocked_source() -> None:
    runner = CliRunner()
    run = runner.invoke(
        curriculum_app, ["--source", "simple_wiki", "--limit", "20", "--commercial-only"]
    )
    assert run.exit_code == 0
    assert json.loads(run.stdout) == {
        "emitted": 0,
        "rejected": {},
        "requested_limit": 20,
        "source": "simple_wiki",
    }
    blocked = runner.invoke(curriculum_app, ["--source", "oxford5000", "--limit", "20"])
    assert blocked.exit_code != 0
    assert "hard-blocked" in blocked.output
    negative = runner.invoke(curriculum_app, ["--source", "simple_wiki", "--limit", "-1"])
    assert negative.exit_code != 0


def test_ai_cli_contract_has_honest_zero_count() -> None:
    run = CliRunner().invoke(
        ai_app, ["--source", "ultrachat_200k", "--limit", "2", "--commercial-only"]
    )
    assert run.exit_code == 0
    output = json.loads(run.stdout)
    assert output["verified_cloud_rows"] == 0
    assert output["emitted"] == 0
    assert output["status"] == "not_configured"
