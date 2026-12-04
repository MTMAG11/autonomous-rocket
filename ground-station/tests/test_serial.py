import threading
import time

from groundstation.comms.manager import LinkState
from groundstation.comms.serial_link import SerialTransport, time_message
from groundstation.core import GroundStationCore
from groundstation.protocol import framing as fr
from groundstation.protocol.models import SensorPacket


def test_serial_transport_parses_over_loopback():
    # pyserial's loop:// echoes written bytes, so write frames into it via the transport's port.
    core = GroundStationCore()
    t = SerialTransport("loop://")
    core.link.connect(lambda: t)
    p = SensorPacket(1, 1, True, True, (0, 0, 1), (0, 0, 0), 24, 1010, 23, 10)
    for i in range(5):
        t._ser.write(fr.encode_sensor(p))
    end = time.monotonic() + 3
    while time.monotonic() < end and core.store.stats.sensor_rx < 5:
        core.pump()
        time.sleep(0.02)
    assert core.store.stats.sensor_rx == 5
    assert core.link.state == LinkState.CONNECTED
    assert not core.simulated  # real transport => MEASURED
    core.link.disconnect()


def test_missing_port_fails_cleanly():
    t = SerialTransport("COM250")
    assert t.open() is False and t.last_error


def test_time_message_carries_local_wall_clock():
    word, value = time_message(1_800_000_000).split()
    assert word == b"TIME"
    assert time.gmtime(int(value))[:6] == time.localtime(1_800_000_000)[:6]
