import random

from groundstation.protocol import framing as fr
from groundstation.protocol.models import (S_BMP_OK, S_IMU_OK, SensorPacket, StatusPacket)
from groundstation.protocol.parser import PacketParser


def sensor(seq=1):
    return SensorPacket(1000, seq, True, True, (0.0, 0.0, 1.0), (0.1, 0.2, 0.3),
                        24.0, 1008.5, 23.0, 40.0)


def status(batt=None):
    return StatusPacket(5000, S_IMU_OK | S_BMP_OK, S_IMU_OK | S_BMP_OK, "v1.0", 0, 0, 0, batt)


def test_roundtrip_sensor_and_status():
    p = PacketParser()
    out = p.feed(fr.encode_sensor(sensor()) + fr.encode_status(status()))
    assert len(out) == 2
    assert out[0].pressure_hpa == 1008.5 and out[0].accel == (0.0, 0.0, 1.0)
    assert out[1].fw_version == "v1.0" and out[1].battery_mv is None
    assert out[1].flag(S_IMU_OK) is True and out[1].flag(0x04) is None


def test_battery_value_preserved():
    out = PacketParser().feed(fr.encode_status(status(batt=7400)))
    assert out[0].battery_mv == 7400


def test_byte_by_byte_feed():
    p = PacketParser()
    got = []
    for b in fr.encode_sensor(sensor()):
        got += p.feed(bytes([b]))
    assert len(got) == 1


def test_crc_error_counted_and_resync():
    bad = bytearray(fr.encode_sensor(sensor(1)))
    bad[10] ^= 0x55
    p = PacketParser()
    out = p.feed(bytes(bad) + fr.encode_sensor(sensor(2)))
    assert [x.seq for x in out] == [2]
    assert p.stats.crc_errors >= 1


def test_garbage_and_truncation():
    p = PacketParser()
    frame = fr.encode_sensor(sensor())
    out = p.feed(b"\x00\xA5\x01garbage" + frame[:10])
    assert out == []
    out = p.feed(frame[10:])
    assert len(out) == 1


def test_wrong_version_and_length_are_malformed():
    frame = bytearray(fr.encode_sensor(sensor()))
    frame[2] = 99
    p = PacketParser()
    assert p.feed(bytes(frame)) == []
    assert p.stats.malformed >= 1


def test_nan_payload_rejected():
    s = SensorPacket(1, 1, True, True, (float("nan"), 0, 1), (0, 0, 0), 0, 1000, 0, 0)
    p = PacketParser()
    assert p.feed(fr.encode_sensor(s)) == []
    assert p.stats.malformed == 1


def test_fuzz_never_raises():
    rng = random.Random(1)
    p = PacketParser()
    good = fr.encode_sensor(sensor())
    for _ in range(300):
        blob = bytearray(rng.randbytes(rng.randint(0, 80)))
        if rng.random() < 0.5:
            blob += good
        p.feed(bytes(blob))
    assert len(p._buf) < PacketParser.MAX_BUFFER + 200
