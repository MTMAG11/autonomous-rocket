# Rocket Ground Station

Python/Qt (PySide6 + pyqtgraph) desktop app for pre-launch diagnostics and telemetry monitoring.
The flight computer is independent of it: the link is one-way and the SD card stays the
authoritative record. Software checks here never certify launch readiness.

## Run
```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e .[dev]
.venv\Scripts\python -m groundstation      # pick the Simulated source, press Connect
.venv\Scripts\python -m pytest
```

## Status
| Milestone | State |
|---|---|
| 1-2 Shell and dashboard | done |
| 3 Simulated telemetry, protocol, parser | done (simulated only; firmware emitter does not exist yet) |
| 4 Live readouts and plots, stale display | done |
| 5 Diagnostics engine | done |
| 6 Real transports (USB serial, UDP) | not started; manager and auto-reconnect already work with the simulator |
| 7 Firmware telemetry emitter | not started; needs review before any firmware change |
| 8 Fault testing | simulator-based tests only |

Layout: `comms/` (transports, connection manager), `protocol/` (framing, parser), `data/`
(store, stats), `diagnostics/`, `export/`, `ui/`. Everything except `ui/` is Qt-free.
See `docs/protocol.md`.
