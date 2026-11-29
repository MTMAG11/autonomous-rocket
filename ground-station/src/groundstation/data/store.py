"""Sensor data management: ring buffers, latest values, staleness, link statistics."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from groundstation.protocol.models import SensorPacket, StatusPacket

CHANNELS = ("pressure_hpa", "bmp_temp_c", "altitude_m", "imu_temp_c",
            "ax", "ay", "az", "gx", "gy", "gz")
HISTORY = 6000  # ~2 min at 50 Hz
RATE_WINDOW_S = 2.0


def sensor_values(p: SensorPacket) -> dict[str, float]:
    return {"pressure_hpa": p.pressure_hpa, "bmp_temp_c": p.bmp_temp_c, "altitude_m": p.altitude_m,
            "imu_temp_c": p.imu_temp_c, "ax": p.accel[0], "ay": p.accel[1], "az": p.accel[2],
            "gx": p.gyro[0], "gy": p.gyro[1], "gz": p.gyro[2]}


@dataclass
class LinkStats:
    sensor_rx: int = 0
    status_rx: int = 0
    seq_lost: int = 0  # sensor packets missing according to seq gaps
    seq_resets: int = 0  # rocket rebooted / counter went backwards
    last_seq: int | None = None
    crc_errors: int = 0
    malformed: int = 0
    discarded_bytes: int = 0
    rx_times: deque = field(default_factory=lambda: deque(maxlen=4000))
    status_times: deque = field(default_factory=lambda: deque(maxlen=100))

    def rate_hz(self, now: float) -> float:
        n = sum(1 for t in self.rx_times if now - t <= RATE_WINDOW_S)
        return n / RATE_WINDOW_S

    @property
    def loss_pct(self) -> float | None:
        total = self.sensor_rx + self.seq_lost
        return None if total == 0 else 100.0 * self.seq_lost / total

    def note_seq(self, seq: int) -> None:
        if self.last_seq is not None:
            gap = (seq - self.last_seq - 1) & 0xFFFF
            if gap > 0x8000:  # went backwards: duplicate or reboot
                self.seq_resets += 1
            else:
                self.seq_lost += gap
        self.last_seq = seq


class SensorStore:
    """Holds history in receive-time order.  History survives disconnects."""

    def __init__(self) -> None:
        self.t: deque[float] = deque(maxlen=HISTORY)  # monotonic receive time
        self.series: dict[str, deque[float]] = {c: deque(maxlen=HISTORY) for c in CHANNELS}
        self.latest: SensorPacket | None = None
        self.latest_at: float | None = None
        self.status: StatusPacket | None = None
        self.status_at: float | None = None
        self.last_source_simulated = False
        self.stats = LinkStats()

    def add_sensor(self, p: SensorPacket, now: float, simulated: bool) -> None:
        self.latest, self.latest_at = p, now
        self.last_source_simulated = simulated
        self.stats.sensor_rx += 1
        self.stats.note_seq(p.seq)
        self.stats.rx_times.append(now)
        self.t.append(now)
        for k, v in sensor_values(p).items():
            self.series[k].append(v)

    def add_status(self, p: StatusPacket, now: float, simulated: bool) -> None:
        self.status, self.status_at = p, now
        self.last_source_simulated = simulated
        self.stats.status_rx += 1
        self.stats.status_times.append(now)

    def age(self, now: float) -> float | None:
        return None if self.latest_at is None else now - self.latest_at

    def is_fresh(self, now: float, limit: float = 1.0) -> bool:
        a = self.age(now)
        return a is not None and a <= limit

    def status_fresh(self, now: float, limit: float = 3.5) -> bool:
        return self.status_at is not None and now - self.status_at <= limit
