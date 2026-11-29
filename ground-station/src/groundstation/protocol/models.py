"""Decoded telemetry packet models (transport independent)."""
from __future__ import annotations

from dataclasses import dataclass

BATTERY_UNAVAILABLE = 0xFFFF  # wire sentinel: "no battery measurement exists"

# SENSOR flags
F_IMU_OK = 0x01
F_BMP_OK = 0x02

# STATUS flags / known-mask bits
S_IMU_OK = 0x01
S_BMP_OK = 0x02
S_SD_OK = 0x04
S_LOGGING = 0x08


@dataclass(frozen=True)
class SensorPacket:
    t_ms: int
    seq: int
    imu_ok: bool
    bmp_ok: bool
    accel: tuple[float, float, float]  # g
    gyro: tuple[float, float, float]  # deg/s
    imu_temp_c: float
    pressure_hpa: float
    bmp_temp_c: float
    altitude_m: float


@dataclass(frozen=True)
class StatusPacket:
    uptime_ms: int
    flags: int
    known: int  # bit set => the firmware actually reports that flag
    fw_version: str
    imu_failures: int
    bmp_failures: int
    timing_gaps: int
    battery_mv: int | None  # None => not available

    def flag(self, bit: int) -> bool | None:
        """True/False if reported by firmware, None if the firmware does not report it."""
        if not self.known & bit:
            return None
        return bool(self.flags & bit)
