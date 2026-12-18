"""Portable, deterministic serialization of an artifact's recorded history.

The output is *unsigned*. ``content_sha256`` detects accidental changes to the
document; anyone who edits it can also recompute that value.
"""

from __future__ import annotations

import os
import sqlite3
from typing import Any

from openorigin import database
from openorigin.fingerprint import canonical_json, manifest_digest, sha256_bytes
from openorigin.provenance import get_history
from openorigin.schemas import UNHASHED_TYPES, ArtifactKind, EntryType, FileRecord

EVIDENCE_FORMAT = "openorigin.evidence/v0.1"
NOTICE = (
    "Unsigned record. It is not an authenticated attestation and does not show that "
    "the claims in it are truthful or complete."
)


def build_evidence(connection: sqlite3.Connection, identifier: str) -> dict[str, Any]:
    history = get_history(connection, identifier)
    referenced = {history.artifact.id}
    for event in history.events:
        referenced.update(event.inputs, event.outputs)

    artifacts = []
    for artifact in database.all_artifacts(connection):
        if artifact.id not in referenced:
            continue
        data = artifact.model_dump(mode="json", exclude={"location"})  # local paths stay local
        data["files"] = [
            f.model_dump(mode="json") for f in database.get_files(connection, artifact.id)
        ]
        for entry in data["files"]:
            if entry["link_target"] and os.path.isabs(entry["link_target"]):
                entry["link_target"] = "<absolute path redacted>"
        artifacts.append(data)

    content = {
        "subject": history.artifact.id,
        "artifacts": sorted(artifacts, key=lambda item: item["id"]),
        "events": [event.model_dump(mode="json") for event in history.events],
    }
    return {
        "format": EVIDENCE_FORMAT,
        "authenticated": False,
        "notice": NOTICE,
        "content_sha256": sha256_bytes(canonical_json(content)),
        **content,
    }


def verify_evidence_document(document: dict[str, Any]) -> bool:
    """Verify evidence content, artifact manifests, and recorded graph references.

    This detects accidental edits and inconsistent digests. It is not authentication:
    an editor can change the claims and recompute every unsigned digest.
    """
    if document.get("format") != EVIDENCE_FORMAT or document.get("authenticated") is not False:
        return False
    required = ("subject", "artifacts", "events", "content_sha256")
    if any(key not in document for key in required):
        return False
    content = {key: document[key] for key in ("subject", "artifacts", "events")}
    try:
        expected = sha256_bytes(canonical_json(content))
        if document["content_sha256"] != expected:
            return False

        artifact_ids: set[str] = set()
        for artifact in document["artifacts"]:
            kind = ArtifactKind(artifact["kind"])
            entries = tuple(FileRecord.model_validate(item) for item in artifact["files"])
            if kind == ArtifactKind.REFERENCE:
                reference_key = canonical_json(
                    [artifact["artifact_type"], artifact["name"], artifact["version"]]
                )
                identifier = f"ref_{sha256_bytes(reference_key)[:32]}"
                if (
                    artifact["digest"] is not None
                    or entries
                    or artifact["file_count"] != 0
                    or artifact["total_size"] != 0
                    or artifact["complete"] is not False
                ):
                    return False
            else:
                digest = manifest_digest(kind, entries)
                identifier = f"art_{digest[:32]}"
                if artifact["digest"] != digest:
                    return False
                if artifact["file_count"] != sum(
                    item.entry_type == EntryType.FILE for item in entries
                ):
                    return False
                if artifact["total_size"] != sum(item.size or 0 for item in entries):
                    return False
                if artifact["complete"] != (
                    not any(item.entry_type in UNHASHED_TYPES for item in entries)
                ):
                    return False
            if artifact["id"] != identifier or identifier in artifact_ids:
                return False
            artifact_ids.add(identifier)

        if document["subject"] not in artifact_ids:
            return False
        for event in document["events"]:
            if not set(event["inputs"] + event["outputs"]) <= artifact_ids:
                return False
    except (KeyError, TypeError, ValueError, RecursionError):
        return False
    return True
