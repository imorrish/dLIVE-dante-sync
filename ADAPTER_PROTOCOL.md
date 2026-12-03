# Adapter contract

The core intentionally does not implement Audinate's private local control protocol. A command adapter lets you connect an approved API, CLI, or Windows automation bridge without changing the planner.

## Source command

`[source].command` must print either:

```json
{"channels": {"1": "Kick", "2": "Snare Top"}}
```

or:

```json
{"channels": [{"channel": 1, "label": "Kick"}]}
```

The command must exit non-zero on a stale connection, authentication error, or incomplete read.

## Dante list command

`[backend].list_command` receives `{device}` and must print:

```json
{
  "device": "M-DANTE-EXAMPLE",
  "tx": {"1": "TX01", "2": "TX02"}
}
```

The `tx` value may alternatively be an array of `{"channel": 1, "label": "TX01"}` rows.

## Dante set command

`[backend].set_command` supports these placeholders:

- `{device}`
- `{channel}`
- `{label}`

The command must exit zero only after the requested channel label has been accepted. Arguments are executed directly with `shell=False`; do not add shell quoting to individual tokens.

## Safety expectations for a real bridge

- Select the device by its exact Dante device name and, ideally, verify its MAC address in the bridge.
- Reject channels outside 1–64.
- Read back after a write and fail on mismatch.
- Keep the control host on the Dante control VLAN; do not expose a write bridge to an untrusted LAN.
- Prefer a vendor-supported Audinate interface. Treat reverse-engineered local-control libraries as lab-only until tested with the card firmware.
