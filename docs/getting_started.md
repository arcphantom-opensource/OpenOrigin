# Getting started

Install as described in the [README](../README.md), then work from your project folder.

## 1. Register what you have

```bash
openorigin scan ./base-model --name base --type model
openorigin scan ./train.jsonl --type dataset
openorigin scan ./tuned-model --name tuned --version 1 --type model
```

For something you cannot fingerprint, such as a hosted model, use `register`. These
`ref_` records have no integrity guarantee.

## 2. Filter the artifact list

Supported artifact types are `model`, `dataset`, `dependency`, `evaluation`, and
`other`.

```bash
openorigin list --type model
openorigin list --type dataset
```

This only filters the displayed results; it does not modify stored artifacts.

## 3. Record how it was built

```bash
openorigin record fine_tuning \
  -i <base-id> -i <dataset-id> -o <tuned-id> \
  --meta framework=pytorch --meta epochs=3 --config training.json
```

Use `--json` when another program or script needs to consume the created event:

```bash
openorigin record fine_tuning \
  -i <base-id> -i <dataset-id> -o <tuned-id> \
  --meta framework=pytorch --meta epochs=3 --config training.json --json
```

Without `--json`, the command keeps its human-readable output. With it, OpenOrigin
prints the created transformation event as JSON, including its ID, type, input and output
artifact IDs, and metadata.

`--meta` values are parsed as JSON when possible, otherwise kept as text. Metadata is
stored verbatim and included in exports, so **never put credentials in it**.

Types: `training`, `fine_tuning`, `preprocessing`, `quantization`, `conversion`,
`evaluation`, `derivation`, `other`. An evaluation needs an input; the rest need an output.

## 4. Ask questions

```bash
openorigin provenance <tuned-id>   # where did it come from?
openorigin impact <dataset-id>     # what was built from this?
openorigin verify <tuned-id>       # do the files still match?
openorigin export <tuned-id> -o evidence.json
openorigin graph <tuned-id>             # Mermaid flowchart
openorigin verify-evidence evidence.json # check the export's content digest
```

`verify` exits `0` when verified, `1` when it is not, and `2` on errors, so it can gate a
script. `--path` checks a copy somewhere else.

## Things that surprise people

- **Identity is content.** Two identical folders are one artifact. A changed folder,
  scanned again, is a new artifact; link them with `record` if one came from the other.
- **Metadata is not overwritten.** Re-scanning can fill blank fields but not replace values.
- **Events cannot yet be edited or deleted.** Check IDs before recording.
- **The database is per folder** by default. Use `OPENORIGIN_DB` to share one.

## Evidence format and verification

The versioned structural schema is bundled at `openorigin/evidence-v0.1.schema.json` and
published in the source tree. It checks document shape and allowed fields. Run
`openorigin verify-evidence FILE` to recompute the SHA-256 digest over the canonical
`subject`, `artifacts`, and `events` content, validate each artifact's manifest digest and
summary fields, and check that event endpoints reference included artifacts. This catches
inconsistent or casually edited evidence; it is not a signature, and anyone who edits the
claims can recompute unsigned digests.
