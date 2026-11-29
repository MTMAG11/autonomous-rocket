"""Binary framing, CRC and packet encode/decode.

Frame: SYNC(2: A5 5A) | version(1) | type(1) | length(1) | payload | CRC16(2, LE)
CRC is CRC-16/CCITT-FALSE over version..payload.  See docs/protocol.md.
"""
from __future__ import annotations

import math
import struct

from .models import (BATTERY_UNAVAILABLE, F_BMP_OK, F_IMU_OK, SensorPacket,
                     StatusPacket)

SYNC = b"\xA5\x5A"
VERSION = 1
TYPE_SENSOR = 1
TYPE_STATUS = 2

_SENSOR = struct.Struct("<IHB10f")
_STATUS = struct.Struct("<IBB8sIIIH")
PAYLOAD_SIZES = {TYPE_SENSOR: _SENSOR.size, TYPE_STATUS: _STATUS.size}
HEADER_LEN = 5
CRC_LEN = 2


def crc16(data: bytes, crc: int = 0xFFFF) -> int:
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def _frame(ptype: int, payload: bytes) -> bytes:
    body = bytes([VERSION, ptype, len(payload)]) + payload
    return SYNC + body + struct.pack("<H", crc16(body))


def encode_sensor(p: SensorPacket) -> bytes:
    flags = (F_IMU_OK if p.imu_ok else 0) | (F_BMP_OK if p.bmp_ok else 0)
    return _frame(TYPE_SENSOR, _SENSOR.pack(
        p.t_ms & 0xFFFFFFFF, p.seq & 0xFFFF, flags, *p.accel, *p.gyro,
        p.imu_temp_c, p.pressure_hpa, p.bmp_temp_c, p.altitude_m))


def encode_status(p: StatusPacket) -> bytes:
    batt = BATTERY_UNAVAILABLE if p.battery_mv is None else p.battery_mv
    return _frame(TYPE_STATUS, _STATUS.pack(
        p.uptime_ms & 0xFFFFFFFF, p.flags, p.known,
        p.fw_version.encode("ascii", "replace")[:8], p.imu_failures,
        p.bmp_failures, p.timing_gaps, batt))


def decode_payload(ptype: int, payload: bytes):
    """Return a packet, or None if the payload is semantically invalid."""
    if ptype == TYPE_SENSOR:
        t, seq, flags, *f = _SENSOR.unpack(payload)
        return SensorPacket(
            t_ms=t, seq=seq, imu_ok=bool(flags & F_IMU_OK), bmp_ok=bool(flags & F_BMP_OK),
            accel=(f[0], f[1], f[2]), gyro=(f[3], f[4], f[5]),
            imu_temp_c=f[6], pressure_hpa=f[7], bmp_temp_c=f[8], altitude_m=f[9])
    if ptype == TYPE_STATUS:
        up, flags, known, fw, imu_f, bmp_f, gaps, batt = _STATUS.unpack(payload)
        return StatusPacket(
            uptime_ms=up, flags=flags, known=known,
            fw_version=fw.rstrip(b"\x00").decode("ascii", "replace"),
            imu_failures=imu_f, bmp_failures=bmp_f, timing_gaps=gaps,
            battery_mv=None if batt == BATTERY_UNAVAILABLE else batt)
    return None


def finite(*vals: float) -> bool:
    return all(math.isfinite(v) for v in vals)
