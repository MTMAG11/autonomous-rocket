"""Telemetry recording and CSV export.  Simulated rows are always flagged."""
from __future__ import annotations

import csv
import datetime as dt
from collections import deque
from pathlib import Path

from groundstation.protocol.models import SensorPacket

COLUMNS = ["received_utc", "source", "rocket_t_ms", "seq", "imu_ok", "bmp_ok",
           "accel_x_g", "accel_y_g", "accel_z_g", "gyro_x_dps", "gyro_y_dps", "gyro_z_dps",
           "imu_temp_c", "pressure_hpa", "bmp_temp_c", "altitude_m"]


class Recorder:
    def __init__(self, max_rows: int = 600_000) -> None:
        self.rows: deque[list] = deque(maxlen=max_rows)

    def add(self, p: SensorPacket, simulated: bool) -> None:
        self.rows.append([
            dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds"),
            "SIMULATED" if simulated else "MEASURED", p.t_ms, p.seq, int(p.imu_ok), int(p.bmp_ok),
            *p.accel, *p.gyro, p.imu_temp_c, p.pressure_hpa, p.bmp_temp_c, p.altitude_m])

    def __len__(self) -> int:
        return len(self.rows)

    def export(self, path: str | Path) -> int:
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(COLUMNS)
            w.writerows(self.rows)
        return len(self.rows)
