"""Register a hosted/reference model without downloading model weights.

Run after installing OpenOrigin:
    python examples/register_reference.py
"""

from pathlib import Path
from tempfile import TemporaryDirectory

from openorigin import OpenOrigin


def main() -> None:
    with TemporaryDirectory(prefix="openorigin-example-") as temporary:
        database = Path(temporary) / "openorigin.db"
        origin = OpenOrigin(database)
        artifact = origin.register(
            "example/base-model",
            version="1.0",
            artifact_type="model",
            description="A hosted model reference; weights are not downloaded.",
        )
        retrieved = origin.get(artifact.id)
        print(f"Registered: {retrieved.label}")
        print(f"ID: {retrieved.id}")
        print(f"Type: {retrieved.artifact_type}")
        print(f"Kind: {retrieved.kind}")
        print(f"Database: {database}")


if __name__ == "__main__":
    main()
