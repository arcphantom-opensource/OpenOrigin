"""Rejection-path coverage for unsigned evidence document verification."""

import copy

import pytest

from openorigin.evidence import verify_evidence_document
from openorigin.fingerprint import canonical_json, sha256_bytes


def _evidence(origin, tmp_path, *, with_files):
    if with_files:
        model = tmp_path / "model.bin"
        model.write_bytes(b"model weights")
        artifact = origin.scan(model)
    else:
        artifact = origin.register("reference-model", artifact_type="model")
    return origin.export_evidence(artifact.id)


def _rehash(document):
    content = {key: document[key] for key in ("subject", "artifacts", "events")}
    document["content_sha256"] = sha256_bytes(canonical_json(content))


@pytest.mark.parametrize(
    ("case", "with_files"),
    [
        ("wrong_format", False),
        ("authenticated_claim", False),
        ("missing_subject", False),
        ("missing_artifacts", False),
        ("missing_events", False),
        ("missing_content_digest", False),
        ("wrong_content_digest", False),
        ("artifacts_not_iterable", False),
        ("invalid_artifact_kind", False),
        ("missing_artifact_kind", False),
        ("missing_artifact_files", False),
        ("files_not_iterable", False),
        ("invalid_file_entry_type", True),
        ("missing_file_path", True),
        ("reference_digest_present", False),
        ("reference_contains_files", False),
        ("reference_file_count_nonzero", False),
        ("reference_total_size_nonzero", False),
        ("reference_marked_complete", False),
        ("artifact_id_mismatch", False),
        ("duplicate_artifact", False),
        ("unknown_subject", False),
        ("manifest_digest_mismatch", True),
        ("manifest_file_count_mismatch", True),
        ("manifest_total_size_mismatch", True),
        ("manifest_completeness_mismatch", True),
        ("event_input_not_in_evidence", False),
        ("event_output_not_in_evidence", False),
        ("event_missing_inputs", False),
        ("event_inputs_not_iterable", False),
    ],
)
def test_verify_evidence_rejects_invalid_documents(case, with_files, origin, tmp_path):
    document = _evidence(origin, tmp_path, with_files=with_files)
    artifact = document["artifacts"][0]

    if case == "wrong_format":
        document["format"] = "openorigin.evidence/v999"
    elif case == "authenticated_claim":
        document["authenticated"] = True
    elif case == "missing_subject":
        del document["subject"]
    elif case == "missing_artifacts":
        del document["artifacts"]
    elif case == "missing_events":
        del document["events"]
    elif case == "missing_content_digest":
        del document["content_sha256"]
    elif case == "wrong_content_digest":
        document["content_sha256"] = "0" * 64
    elif case == "artifacts_not_iterable":
        document["artifacts"] = None
    elif case == "invalid_artifact_kind":
        artifact["kind"] = "unknown-kind"
    elif case == "missing_artifact_kind":
        del artifact["kind"]
    elif case == "missing_artifact_files":
        del artifact["files"]
    elif case == "files_not_iterable":
        artifact["files"] = None
    elif case == "invalid_file_entry_type":
        artifact["files"][0]["entry_type"] = "unknown-entry"
    elif case == "missing_file_path":
        del artifact["files"][0]["path"]
    elif case == "reference_digest_present":
        artifact["digest"] = "0" * 64
    elif case == "reference_contains_files":
        artifact["files"] = [
            {
                "path": "weights.bin",
                "entry_type": "file",
                "size": 1,
                "sha256": "0" * 64,
                "link_target": None,
            }
        ]
    elif case == "reference_file_count_nonzero":
        artifact["file_count"] = 1
    elif case == "reference_total_size_nonzero":
        artifact["total_size"] = 1
    elif case == "reference_marked_complete":
        artifact["complete"] = True
    elif case == "artifact_id_mismatch":
        artifact["id"] = "ref_invalid"
    elif case == "duplicate_artifact":
        document["artifacts"].append(copy.deepcopy(artifact))
    elif case == "unknown_subject":
        document["subject"] = "ref_missing"
    elif case == "manifest_digest_mismatch":
        artifact["digest"] = "0" * 64
    elif case == "manifest_file_count_mismatch":
        artifact["file_count"] += 1
    elif case == "manifest_total_size_mismatch":
        artifact["total_size"] += 1
    elif case == "manifest_completeness_mismatch":
        artifact["complete"] = not artifact["complete"]
    elif case == "event_input_not_in_evidence":
        document["events"] = [{"inputs": ["ref_missing"], "outputs": []}]
    elif case == "event_output_not_in_evidence":
        document["events"] = [{"inputs": [], "outputs": ["art_missing"]}]
    elif case == "event_missing_inputs":
        document["events"] = [{"outputs": []}]
    elif case == "event_inputs_not_iterable":
        document["events"] = [{"inputs": None, "outputs": []}]

    if case not in {
        "missing_subject",
        "missing_artifacts",
        "missing_events",
        "missing_content_digest",
        "wrong_content_digest",
    }:
        _rehash(document)

    assert not verify_evidence_document(document), case
