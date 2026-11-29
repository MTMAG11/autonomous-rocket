"""GUI-independent core: ties transport -> parser -> store -> diagnostics together.

Drive it by calling `pump()` regularly (the Qt UI does so from a timer; tests call it directly).
"""
from __future__ import annotations

import queue
import time

from groundstation.comms.manager import ConnectionManager
from groundstation.data.store import SensorStore
from groundstation.diagnostics.engine import CheckResult, Overall, overall, run_checks
from groundstation.export.csv_export import Recorder
from groundstation.protocol.models import SensorPacket, StatusPacket
from groundstation.protocol.parser import PacketParser


class GroundStationCore:
    def __init__(self) -> None:
        self.link = ConnectionManager()
        self.parser = PacketParser()
        self.store = SensorStore()
        self.recorder = Recorder()
        self._active = None  # transport the parser state belongs to
        self.checks: list[CheckResult] = []
        self.overall: Overall = overall([])

    @property
    def simulated(self) -> bool:
        return self.store.last_source_simulated

    def pump(self, now: float | None = None) -> int:
        """Drain the transport queue, update link state and diagnostics.  Returns packets handled."""
        now = time.monotonic() if now is None else now
        link = self.link
        link.tick(now)
        t = link.transport
        n = 0
        if t is not None:
            if t is not self._active:  # new connection: never splice bytes across sessions
                self.parser.reset()
                self._active = t
            sim = t.is_simulated
            while True:
                try:
                    data = t.rx.get_nowait()
                except queue.Empty:
                    break
                for pkt in self.parser.feed(data):
                    n += 1
                    link.note_packet(now)
                    if isinstance(pkt, SensorPacket):
                        self.store.add_sensor(pkt, now, sim)
                        self.recorder.add(pkt, sim)
                    elif isinstance(pkt, StatusPacket):
                        self.store.add_status(pkt, now, sim)
        ps = self.parser.stats
        s = self.store.stats
        s.crc_errors, s.malformed, s.discarded_bytes = ps.crc_errors, ps.malformed, ps.discarded_bytes
        self.checks = run_checks(self.store, link, now)
        self.overall = overall(self.checks)
        return n
