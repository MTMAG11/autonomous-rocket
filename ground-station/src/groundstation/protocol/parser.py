"""Streaming parser: bytes in, packets out.  Never raises on bad input."""
from __future__ import annotations

import struct
from dataclasses import dataclass

from . import framing as fr


@dataclass
class ParserStats:
    frames_ok: int = 0
    crc_errors: int = 0
    malformed: int = 0  # bad version/type/length or non-finite payload
    discarded_bytes: int = 0  # bytes skipped while hunting for SYNC


class PacketParser:
    MAX_BUFFER = 4096

    def __init__(self) -> None:
        self._buf = bytearray()
        self.stats = ParserStats()

    def reset(self) -> None:
        self._buf.clear()

    def feed(self, data: bytes) -> list:
        self._buf += data
        out = []
        buf = self._buf
        while True:
            i = buf.find(fr.SYNC)
            if i < 0:
                # keep a trailing partial SYNC byte
                keep = 1 if buf[-1:] == fr.SYNC[:1] else 0
                self.stats.discarded_bytes += len(buf) - keep
                del buf[:len(buf) - keep]
                break
            if i:
                self.stats.discarded_bytes += i
                del buf[:i]
            if len(buf) < fr.HEADER_LEN:
                break
            version, ptype, length = buf[2], buf[3], buf[4]
            if version != fr.VERSION or fr.PAYLOAD_SIZES.get(ptype) != length:
                self.stats.malformed += 1
                del buf[:1]  # resync: drop this SYNC byte and look again
                continue
            total = 5 + length + fr.CRC_LEN
            if len(buf) < total:
                break  # wait for rest of frame
            body = bytes(buf[2:5 + length])
            (rx_crc,) = struct.unpack("<H", buf[5 + length:total])
            if rx_crc != fr.crc16(body):
                self.stats.crc_errors += 1
                del buf[:1]
                continue
            pkt = fr.decode_payload(ptype, bytes(buf[5:5 + length]))
            del buf[:total]
            if pkt is None or not _sane(pkt):
                self.stats.malformed += 1
                continue
            self.stats.frames_ok += 1
            out.append(pkt)
        if len(buf) > self.MAX_BUFFER:
            self.stats.discarded_bytes += len(buf)
            buf.clear()
        return out


def _sane(pkt) -> bool:
    from .models import SensorPacket
    if isinstance(pkt, SensorPacket):
        return fr.finite(*pkt.accel, *pkt.gyro, pkt.imu_temp_c, pkt.pressure_hpa,
                         pkt.bmp_temp_c, pkt.altitude_m)
    return True
