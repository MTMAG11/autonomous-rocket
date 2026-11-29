"""Simulated rocket-on-the-pad telemetry source (development only).

Everything it emits is synthetic.  `is_simulated = True` makes the whole pipeline
tag the data SIMULATED, in the UI and in CSV exports.
"""
from __future__ import annotations

import math
import random
import threading
import time

from groundstation.protocol import framing as fr
from groundstation.protocol.models import (S_BMP_OK, S_IMU_OK, S_LOGGING, S_SD_OK,
                                           SensorPacket, StatusPacket)

from .base import Transport, TransportState


class SimulatedTransport(Transport):
    is_simulated = True
    name = "Simulated"

    def __init__(self, rate_hz: float = 50.0) -> None:
        super().__init__()
        self.rate_hz = rate_hz
        # fault injection (adjustable while running)
        self.drop_prob = 0.0
        self.corrupt_prob = 0.0
        self.garbage_prob = 0.0
        self.imu_fault = False
        self.bmp_fault = False
        self.sd_fault = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._pause_until = 0.0  # radio silence, transport stays "open"
        self._unplug = False
        self._seq = 0

    # --- fault helpers used by the UI / tests ---
    def silence(self, seconds: float) -> None:
        """Stop sending but stay open (link goes stale)."""
        self._pause_until = time.monotonic() + seconds

    def unplug(self) -> None:
        """Simulate the device vanishing: transport reports FAILED until reopened."""
        self._unplug = True

    # --- Transport API ---
    def open(self) -> bool:
        if self._thread and self._thread.is_alive():
            return True
        self._unplug = False
        self._stop.clear()
        self._set_state(TransportState.OPEN)
        self._thread = threading.Thread(target=self._run, name="sim-transport", daemon=True)
        self._thread.start()
        return True

    def close(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1)
        self._set_state(TransportState.CLOSED)

    # --- generator ---
    def _run(self) -> None:
        t0 = time.monotonic()
        period = 1.0 / self.rate_hz
        next_t = t0
        next_status = t0
        while not self._stop.is_set():
            now = time.monotonic()
            if self._unplug:
                self.last_error = "simulated device unplugged"
                self._set_state(TransportState.FAILED)
                return
            if now >= next_t:
                next_t += period
                if next_t < now:  # fell far behind: don't burst
                    next_t = now + period
                if now >= self._pause_until:
                    self._emit(self._sensor(now - t0))
                    if now >= next_status:
                        next_status = now + 1.0
                        self._emit(self._status(now - t0))
            time.sleep(0.002)

    def _emit(self, frame: bytes) -> None:
        if random.random() < self.drop_prob:
            return
        if random.random() < self.corrupt_prob:
            b = bytearray(frame)
            b[random.randrange(len(b))] ^= 0xFF
            frame = bytes(b)
        if random.random() < self.garbage_prob:
            self._push(bytes(random.randrange(256) for _ in range(random.randint(1, 12))))
        self._push(frame)

    def _sensor(self, t: float) -> bytes:
        r = random.gauss
        pressure = 1008.0 + 0.15 * math.sin(t / 7) + r(0, 0.04)
        alt = 44330.0 * (1.0 - (pressure / 1013.25) ** 0.1903)
        p = SensorPacket(
            t_ms=int(t * 1000), seq=self._seq, imu_ok=not self.imu_fault, bmp_ok=not self.bmp_fault,
            accel=(r(0.004, 0.003), r(-0.002, 0.003), r(1.0, 0.004)),
            gyro=(r(0, 0.05), r(0, 0.05), r(0, 0.05)),
            imu_temp_c=24.0 + 0.1 * math.sin(t / 30), pressure_hpa=pressure,
            bmp_temp_c=23.0 + 0.1 * math.sin(t / 30), altitude_m=alt)
        self._seq = (self._seq + 1) & 0xFFFF
        return fr.encode_sensor(p)

    def _status(self, t: float) -> bytes:
        flags = (0 if self.imu_fault else S_IMU_OK) | (0 if self.bmp_fault else S_BMP_OK)
        flags |= 0 if self.sd_fault else (S_SD_OK | S_LOGGING)
        return fr.encode_status(StatusPacket(
            uptime_ms=int(t * 1000), flags=flags, known=S_IMU_OK | S_BMP_OK | S_SD_OK | S_LOGGING,
            fw_version="SIM-0.1", imu_failures=1 if self.imu_fault else 0,
            bmp_failures=1 if self.bmp_fault else 0, timing_gaps=0,
            battery_mv=None))  # no battery hardware exists: never invent a value
