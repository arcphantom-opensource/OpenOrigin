import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

from openorigin import OpenOrigin

SCHEMA_PATH = Path(__file__).parents[1] / "src" / "openorigin" / "evidence-v0.1.schema.json"


def test_evidence_export_matches_published_schema(tmp_path):
    origin = OpenOrigin(tmp_path / "openorigin.db")
    artifact = origin.register("reference-model", artifact_type="model")
    evidence = origin.export_evidence(artifact.id)
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errors = list(validator.iter_errors(evidence))
    assert not errors, "\n".join(error.message for error in errors)


def test_schema_rejects_authenticated_claims_and_unknown_fields(tmp_path):
    origin = OpenOrigin(tmp_path / "openorigin.db")
    artifact = origin.register("reference-model", artifact_type="model")
    evidence = origin.export_evidence(artifact.id)
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    evidence["authenticated"] = True
    evidence["unexpected"] = "field"
    assert list(validator.iter_errors(evidence))
