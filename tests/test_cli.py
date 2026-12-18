import json
import os
import subprocess
import sys

import pytest
from typer.testing import CliRunner

from openorigin import __version__
from openorigin.cli import app

runner = CliRunner()


def run(*args, code=0):
    result = runner.invoke(app, [str(a) for a in args])
    assert result.exit_code == code, (result.output, result.exception)
    return result


def scan(path, *args):
    return json.loads(run("scan", path, "--json", *args).stdout)["id"]


def test_help_and_version():
    output = run("--help").output
    for command in (
        "scan",
        "list",
        "inspect",
        "provenance",
        "graph",
        "verify",
        "verify-evidence",
        "record",
        "impact",
    ):
        assert command in output
    assert __version__ in run("--version").output


def test_full_workflow(model_dir, tmp_path):
    base = scan(model_dir / "weights.bin", "--name", "base", "--type", "model")
    tuned = scan(model_dir, "--name", "tuned", "--version", "2")
    data = json.loads(run("register", "squad", "--type", "dataset", "--json").stdout)["id"]
    (tmp_path / "config.json").write_text('{"lr": 0.1, "epochs": 1}')
    run(
        "record",
        "fine_tuning",
        "-i",
        base,
        "-i",
        data,
        "-o",
        tuned,
        "--config",
        tmp_path / "config.json",
        "--meta",
        "epochs=3",
        "--meta",
        "framework=pytorch",
    )
    run("record", "evaluation", "-i", tuned, "--meta", "accuracy=0.5")

    assert "tuned 2" in run("list").output
    assert "squad" in run("list", "--type", "dataset").output
    assert "tuned" not in run("list", "--type", "dataset").output
    all_artifacts = json.loads(run("list", "--json").stdout)
    model_artifacts = json.loads(run("list", "--type", "model", "--json").stdout)
    assert model_artifacts
    assert all(item["artifact_type"] == "model" for item in model_artifacts)
    assert {item["id"] for item in model_artifacts} <= {item["id"] for item in all_artifacts}
    assert "weights.bin" in run("inspect", tuned).output
    tree = run("provenance", tuned).output
    for text in ("fine_tuning", "squad", "epochs=3", "lr=0.1", "Evaluated:", "accuracy=0.5"):
        assert text in tree
    assert "tuned" in run("impact", data).output
    assert "VERIFIED" in run("verify", tuned).output
    assert json.loads(run("export", tuned).stdout)["subject"] == tuned

    run("export", tuned, "--output", tmp_path / "evidence.json")
    run("export", tuned, "--output", tmp_path / "evidence.json", code=2)  # no overwrite


def test_verify_exit_code_and_output(model_dir):
    artifact = scan(model_dir)
    (model_dir / "config.json").write_text("changed")
    output = run("verify", artifact, code=1).output
    assert "MODIFIED" in output and "config.json" in output
    report = json.loads(run("verify", artifact, "--json", code=1).stdout)
    assert report["modified"] == ["config.json"]


@pytest.mark.parametrize(
    "args",
    [["inspect", "art_00000000"], ["verify", "art_00000000"], ["provenance", "art_00000000"]],
)
def test_unknown_artifact(model_dir, args):
    scan(model_dir)
    assert "No artifact matches" in run(*args, code=2).output


def test_actionable_errors(model_dir, tmp_path):
    assert "openorigin scan PATH" in run("list", code=2).output
    assert not (tmp_path / ".openorigin").exists()
    assert "does not exist" in run("scan", tmp_path / "nope", code=2).output
    artifact = scan(model_dir)
    assert (
        "key=value"
        in run(
            "record",
            "other",
            "-o",
            artifact,
            "--meta",
            "bad",
            code=2,
        ).output
    )
    (tmp_path / "bad.json").write_text("[1]")
    run(
        "record",
        "other",
        "-o",
        artifact,
        "--config",
        tmp_path / "bad.json",
        code=2,
    )
    run(
        "record",
        "other",
        "-o",
        artifact,
        "--config",
        tmp_path / "absent.json",
        code=2,
    )


def test_db_option(model_dir, tmp_path):
    run("--db", tmp_path / "custom.db", "scan", model_dir)
    assert (tmp_path / "custom.db").is_file()
    assert "model" in run("--db", tmp_path / "custom.db", "list").output


@pytest.mark.skipif(os.name == "nt", reason="Windows forbids control characters in names")
def test_control_characters_are_escaped(model_dir):
    (model_dir / "evil\x1b[31m.txt").write_text("x")
    output = run("inspect", scan(model_dir)).output
    assert "\x1b" not in output and "evil\\x1b" in output


def test_closed_pipe_is_not_reported_as_an_error(tmp_path):
    for index in range(2000):
        (tmp_path / f"file-{index:05}.txt").write_text("x")
    database = tmp_path / "state" / "db"
    artifact = json.loads(run("--db", database, "scan", tmp_path, "--json").stdout)["id"]
    command = [sys.executable, "-c", "from openorigin.cli import app; app()"]
    process = subprocess.Popen(
        [*command, "--db", str(database), "inspect", artifact],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    process.stdout.close()
    stderr = process.stderr.read().decode()
    process.stderr.close()
    process.wait()
    assert "Broken pipe" not in stderr and "Traceback" not in stderr


def test_mermaid_graph_export(tmp_path):
    base_id = json.loads(run("register", "base-model", "--type", "model", "--json").stdout)["id"]
    data_id = json.loads(run("register", "training-data", "--type", "dataset", "--json").stdout)[
        "id"
    ]
    output_id = json.loads(run("register", "tuned-model", "--type", "model", "--json").stdout)["id"]
    run("record", "fine_tuning", "-i", base_id, "-i", data_id, "-o", output_id)
    benchmark_id = json.loads(
        run("register", "benchmark-data", "--type", "dataset", "--json").stdout
    )["id"]
    run("record", "evaluation", "-i", output_id, "-i", benchmark_id)

    diagram = run("graph", output_id).stdout
    assert diagram.startswith("flowchart LR")
    assert "fine_tuning" in diagram
    assert f"a_{base_id} --> e_" in diagram
    assert f"a_{data_id} --> e_" in diagram
    assert f"--> a_{output_id}" in diagram
    assert f"a_{benchmark_id}[" in diagram
    assert "evaluation" in diagram

    destination = tmp_path / "lineage.mmd"
    run("graph", output_id, "--output", destination)
    assert destination.read_text(encoding="utf-8") == diagram
    run("graph", output_id, "--output", destination, code=2)


def test_verify_evidence_detects_modified_export(tmp_path):
    artifact_id = json.loads(run("register", "sample", "--type", "model", "--json").stdout)["id"]
    output = tmp_path / "evidence.json"
    run("export", artifact_id, "--output", output)
    assert "VERIFIED" in run("verify-evidence", output).output

    document = json.loads(output.read_text(encoding="utf-8"))
    document["subject"] = "tampered"
    output.write_text(json.dumps(document), encoding="utf-8")
    assert "INVALID" in run("verify-evidence", output, code=1).output


@pytest.mark.parametrize("invalid_type", ["not-a-type", "MODEL", ""])
def test_invalid_artifact_type_filter_cli(invalid_type):
    output = run("list", "--type", invalid_type, code=2).output
    assert "type" in output.lower()


def test_invalid_artifact_type_filter_sdk(origin):
    from openorigin.exceptions import InvalidInputError

    with pytest.raises(InvalidInputError):
        origin.list_artifacts(artifact_type="not-a-type")


def test_record_json_output():
    base_id = json.loads(
        run("register", "base-model", "--type", "model", "--json").stdout
    )["id"]
    output_id = json.loads(
        run("register", "tuned-model", "--type", "model", "--json").stdout
    )["id"]

    event = json.loads(
        run(
            "record",
            "fine_tuning",
            "--input",
            base_id,
            "--output",
            output_id,
            "--meta",
            "epochs=2",
            "--json",
        ).stdout
    )

    assert event["event_type"] == "fine_tuning"
    assert event["inputs"] == [base_id]
    assert event["outputs"] == [output_id]
    assert event["metadata"] == {"epochs": 2}
    assert event["id"]
