# M-DANTE 64×64 label sync

A small, dependency-free Python/`uv` project that plans and applies dLive-to-Dante transmit-label changes safely.

It solves the important part that a simple 1:1 copy misses: **the desk input number and M-DANTE transmit socket may not be the same**. A patch CSV explicitly maps each Dante TX socket to the desk/source channel whose name it should receive.

## Important integration boundary

M-DANTE labels are owned by the Dante device, separately from dLive/GLD strip names. Audinate's local Dante control protocol is not a stable public API, so this project does **not** embed reverse-engineered write packets. Instead it provides:

- a complete mapping, normalization, duplicate handling, diff, rollback, dry-run, and watch engine;
- a safe CSV source for immediate use;
- a JSON command-source contract for a dLive name reader;
- a JSON command-backend contract for an approved Dante API/CLI/automation bridge;
- a state-file backend and fake Dante CLI for development and CI.

This keeps the production-specific control mechanism isolated. See [`ADAPTER_PROTOCOL.md`](ADAPTER_PROTOCOL.md).

## Quick start

Requirements: `uv` and Python 3.11+.

```bash
cd mdante-label-sync
uv sync
cp examples/config.toml config.toml

# Validate local files only
uv run mdante-label-sync --config config.toml validate

# Read source and current Dante state, then show a no-write diff
uv run mdante-label-sync --config config.toml plan

# Apply to the example state file. Both safety arguments are mandatory.
uv run mdante-label-sync --config config.toml apply \
  --write --confirm-device M-DANTE-EXAMPLE
```

Run from the repository root so command-adapter paths resolve consistently.

## Configuration

### 1. Supply desk labels

CSV mode is deterministic and useful while validating the patch:

```toml
[source]
kind = "csv"
path = "examples/dlive-labels.csv"
```

CSV format:

```csv
channel,label
1,Kick
2,Snare Top
3,Snare Bottom
```

For live retrieval, set `kind = "command"`. The command must print JSON containing source channel numbers and names. The adapter contract includes examples.

### 2. Represent the actual I/O patch

Use identity mapping only when source channel N is definitely routed to M-DANTE TX N:

```toml
[mapping]
mode = "identity"
channels = 64
```

For a real show, prefer an explicit patch:

```toml
[mapping]
mode = "csv"
channels = 64
path = "examples/patch.csv"
```

```csv
dante_tx,source_channel
1,17
2,18
3,1
4,2
```

This example means M-DANTE TX 1 should be labelled from source channel 17—not source channel 1.

### 3. Connect the Dante writer

The included state-file backend is a safe simulator:

```toml
[backend]
kind = "statefile"
device = "M-DANTE-EXAMPLE"
state_path = "examples/mock-dante-state.json"
rollback_on_error = true
```

For hardware, switch to `kind = "command"` and configure argument arrays for a bridge that can list and set transmit labels:

```toml
[backend]
kind = "command"
device = "YOUR-EXACT-DANTE-DEVICE-NAME"
list_command = ["your-dante-bridge", "list-tx", "--device", "{device}"]
set_command = ["your-dante-bridge", "set-tx-label", "--device", "{device}", "--channel", "{channel}", "--label", "{label}"]
rollback_on_error = true
```

Commands run directly with `shell=False`. Supported placeholders are `{device}`, `{channel}`, and `{label}`.

## Label policy

Defaults are conservative and configurable:

```toml
[labels]
max_length = 31
ascii_only = true
space_replacement = "_"
allowed_pattern = "[^A-Za-z0-9_-]+"
empty_policy = "keep"
deduplicate = true
```

Examples:

- `Snare Top` → `Snare_Top`
- a second `Snare Top` → `Snare_Top_2`
- an empty desk label stays unchanged when `empty_policy = "keep"`
- over-length labels are truncated before de-duplication

Confirm the character and length policy against the exact Dante firmware/controller version before production use.

## Commands

```bash
# Structural validation only
uv run mdante-label-sync --config config.toml validate

# Validation plus source/backend query
uv run mdante-label-sync --config config.toml validate --connect

# Human-readable or JSON change plan
uv run mdante-label-sync --config config.toml plan
uv run mdante-label-sync --config config.toml plan --json

# One controlled write pass
uv run mdante-label-sync --config config.toml apply \
  --write --confirm-device YOUR-EXACT-DANTE-DEVICE-NAME

# Reconcile continuously; stop with Ctrl+C
uv run mdante-label-sync --config config.toml watch \
  --write --confirm-device YOUR-EXACT-DANTE-DEVICE-NAME --interval 15
```

`apply` and `watch` refuse to write unless both `--write` and the exact configured device name are supplied. On a partial failure, already-applied changes are rolled back by default.

## Recommended rollout for the M-DANTE card

1. Back up the current Dante configuration/preset in Dante Controller.
2. Put the management host on the Dante control network and verify only one intended card matches the configured device name.
3. Populate `dlive-labels.csv` and the real I/O patch.
4. Run `plan`; manually compare all 64 mappings with the dLive I/O Port output patch.
5. Test the command bridge against unused channels or a lab card.
6. Run a single `apply` during a maintenance window.
7. Read labels back and run `plan` again; the expected result is zero changes.
8. Enable `watch` only after one-shot operation is stable. Do not run multiple writers.

## Tests

```bash
uv run python -m unittest discover -s tests -v
```

The suite covers normalization, duplicate labels, non-identity patching, state-file apply behavior, safety confirmation, and command-adapter execution.
