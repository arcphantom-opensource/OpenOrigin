"""Recording transformation events and querying lineage and impact."""

from __future__ import annotations

import sqlite3
import uuid
from datetime import UTC, datetime

from openorigin import database
from openorigin.graph import ProvenanceGraph
from openorigin.metadata import resolve_artifact
from openorigin.schemas import (
    Artifact,
    History,
    ImpactReport,
    TransformationEvent,
    TransformationRequest,
)


def record_event(
    connection: sqlite3.Connection, request: TransformationRequest
) -> TransformationEvent:
    """Validate and store an event. Call inside a write transaction."""

    def resolve(identifiers: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(sorted({resolve_artifact(connection, item).id for item in identifiers}))

    event = TransformationEvent(
        id=f"evt_{uuid.uuid4().hex}",
        event_type=request.event_type,
        inputs=resolve(request.inputs),
        outputs=resolve(request.outputs),
        metadata=request.metadata,
        occurred_at=request.occurred_at,
        recorded_at=datetime.now(UTC),
    )
    # Adding to the graph raises CycleError before anything is written.
    ProvenanceGraph(database.all_events(connection)).add_event(event)
    database.insert_event(connection, event)
    return event


def get_history(connection: sqlite3.Connection, identifier: str) -> History:
    artifact = resolve_artifact(connection, identifier)
    graph = ProvenanceGraph(database.history_events(connection, artifact.id))
    return History(
        artifact=artifact,
        ancestors=_select(connection, graph.ancestors(artifact.id)),
        events=tuple(graph.lineage_events(artifact.id)),
    )


def get_impact(connection: sqlite3.Connection, identifier: str) -> ImpactReport:
    """Report what is *recorded* as downstream. Unrecorded uses cannot be detected."""
    artifact = resolve_artifact(connection, identifier)
    graph = ProvenanceGraph(database.downstream_events(connection, artifact.id))
    return ImpactReport(
        source=artifact,
        artifacts=_select(connection, graph.descendants(artifact.id)),
        events=tuple(graph.downstream_events(artifact.id)),
    )


def _select(connection: sqlite3.Connection, identifiers: set[str]) -> tuple[Artifact, ...]:
    return database.artifacts_by_ids(connection, identifiers)
