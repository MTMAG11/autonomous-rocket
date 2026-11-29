"""Pre-launch diagnostic checks.

Rules:
* Nothing is assumed OK.  If the rocket has not reported it (or the report is
  stale), the check is UNVERIFIED.
* These checks verify what the ground station has *seen*.  They are not a launch
  readiness certification, and no result here says "safe to launch".
"""
from __future__ import annotations

import enum
import math
from dataclasses import dataclass

from groundstation.comms.manager import ConnectionManager, LinkState
from groundstation.data.store import SensorStore
from groundstation.protocol.models import S_BMP_OK, S_IMU_OK, S_LOGGING, S_SD_OK

DISCLAIMER = ("Software diagnostics only. They cannot confirm the rocket is safe to launch; "
              "follow your own pre-launch checklist and range safety procedures.")


class CheckState(enum.IntEnum):  # ordered by severity for "worst of"
    VERIFIED = 0
    UNVERIFIED = 1
    WARNING = 2
    FAILED = 3


@dataclass(frozen=True)
class CheckResult:
    key: str
    name: str
    state: CheckState
    detail: str
    simulated: bool = False


@dataclass(frozen=True)
class Overall:
    label: str
    state: CheckState


def _pressure_plausible(p: float) -> bool:
    return 300.0 < p < 1250.0


def run_checks(store: SensorStore, link: ConnectionManager, now: float,
               battery_min_mv: int | None = None, battery_warn_mv: int | None = None
               ) -> list[CheckResult]:
    sim = store.last_source_simulated
    st = store.status
    live = link.state == LinkState.CONNECTED
    sfresh = live and store.status_fresh(now)
    out: list[CheckResult] = []

    def add(key, name, state, detail):
        out.append(CheckResult(key, name, state, detail, sim and state != CheckState.UNVERIFIED))

    # --- telemetry link ---
    if link.state == LinkState.CONNECTED:
        add("link", "Telemetry link", CheckState.VERIFIED, "packets arriving")
    elif link.state == LinkState.STALE:
        add("link", "Telemetry link", CheckState.FAILED, "no packets; displayed data is not live")
    elif link.state == LinkState.LOST:
        add("link", "Telemetry link", CheckState.FAILED, "link lost, reconnecting")
    elif link.state == LinkState.CONNECTING:
        add("link", "Telemetry link", CheckState.UNVERIFIED, "waiting for first packet")
    else:
        add("link", "Telemetry link", CheckState.UNVERIFIED, "not connected")

    # --- BMP388 ---
    sensor_fresh = live and store.is_fresh(now)
    if not sensor_fresh and not sfresh:
        add("bmp", "BMP388 barometer", CheckState.UNVERIFIED, "no live data")
    else:
        s = store.latest
        reported = st.flag(S_BMP_OK) if (st and sfresh) else None
        if (reported is False) or (s and sensor_fresh and not s.bmp_ok):
            add("bmp", "BMP388 barometer", CheckState.FAILED, "sensor reports read failure")
        elif s and sensor_fresh and not _pressure_plausible(s.pressure_hpa):
            add("bmp", "BMP388 barometer", CheckState.WARNING,
                f"pressure {s.pressure_hpa:.1f} hPa outside plausible range")
        elif s and sensor_fresh and s.bmp_ok and reported is not False:
            add("bmp", "BMP388 barometer", CheckState.VERIFIED,
                f"{s.pressure_hpa:.2f} hPa, {s.bmp_temp_c:.1f} C")
        else:
            add("bmp", "BMP388 barometer", CheckState.UNVERIFIED, "no live sensor packet")

    # --- ICM42688-P ---
    if not sensor_fresh and not sfresh:
        add("imu", "ICM42688-P IMU", CheckState.UNVERIFIED, "no live data")
    else:
        s = store.latest
        reported = st.flag(S_IMU_OK) if (st and sfresh) else None
        if (reported is False) or (s and sensor_fresh and not s.imu_ok):
            add("imu", "ICM42688-P IMU", CheckState.FAILED, "sensor reports read failure")
        elif s and sensor_fresh and s.imu_ok:
            mag = math.sqrt(sum(a * a for a in s.accel))
            if not 0.5 < mag < 1.5:
                add("imu", "ICM42688-P IMU", CheckState.WARNING,
                    f"|a| = {mag:.2f} g (expected ~1 g at rest)")
            else:
                add("imu", "ICM42688-P IMU", CheckState.VERIFIED, f"|a| = {mag:.3f} g")
        else:
            add("imu", "ICM42688-P IMU", CheckState.UNVERIFIED, "no live sensor packet")

    # --- SD card / logging (firmware must report these) ---
    for key, name, bit, ok_msg, bad_msg in (
            ("sd", "SD card", S_SD_OK, "card present", "card not available"),
            ("log", "Data logging", S_LOGGING, "logging active", "logging not active")):
        if not (st and sfresh):
            add(key, name, CheckState.UNVERIFIED, "no live status")
            continue
        v = st.flag(bit)
        if v is None:
            add(key, name, CheckState.UNVERIFIED, "firmware does not report this")
        else:
            add(key, name, CheckState.VERIFIED if v else CheckState.FAILED, ok_msg if v else bad_msg)

    # --- sensor error counters ---
    if not (st and sfresh):
        add("errors", "Sensor errors", CheckState.UNVERIFIED, "no live status")
    else:
        total = st.imu_failures + st.bmp_failures
        if total:
            add("errors", "Sensor errors", CheckState.WARNING,
                f"IMU {st.imu_failures}, BMP {st.bmp_failures} since boot")
        else:
            add("errors", "Sensor errors", CheckState.VERIFIED, "no failures since boot")

    # --- battery ---
    if not (st and sfresh):
        add("battery", "Battery", CheckState.UNVERIFIED, "no live status")
    elif st.battery_mv is None:
        add("battery", "Battery", CheckState.UNVERIFIED, "no battery measurement available")
    elif battery_min_mv is None:
        add("battery", "Battery", CheckState.UNVERIFIED,
            f"{st.battery_mv / 1000:.2f} V reported; no acceptance thresholds configured")
    elif st.battery_mv < battery_min_mv:
        add("battery", "Battery", CheckState.FAILED, f"{st.battery_mv / 1000:.2f} V below minimum")
    elif battery_warn_mv is not None and st.battery_mv < battery_warn_mv:
        add("battery", "Battery", CheckState.WARNING, f"{st.battery_mv / 1000:.2f} V low")
    else:
        add("battery", "Battery", CheckState.VERIFIED, f"{st.battery_mv / 1000:.2f} V")
    return out


def overall(results: list[CheckResult]) -> Overall:
    worst = max((r.state for r in results), default=CheckState.UNVERIFIED)
    label = {CheckState.FAILED: "FAULT DETECTED", CheckState.WARNING: "ATTENTION",
             CheckState.UNVERIFIED: "CHECKS INCOMPLETE",
             CheckState.VERIFIED: "ALL CHECKS VERIFIED"}[worst]
    return Overall(label, worst)
