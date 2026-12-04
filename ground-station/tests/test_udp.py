import socket
import time

from groundstation.comms.manager import LinkState
from groundstation.comms.udp_link import UdpTransport
from groundstation.core import GroundStationCore
from groundstation.protocol import framing as fr
from groundstation.protocol.models import SensorPacket


def test_udp_sends_time_and_receives_telemetry():
    rocket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)  # stand-in for the ESP32
    rocket.bind(("127.0.0.1", 0))
    rocket.settimeout(3)
    core = GroundStationCore()
    core.link.connect(lambda: UdpTransport("127.0.0.1", rocket.getsockname()[1]))
    try:
        msg, ground = rocket.recvfrom(64)
        assert msg.startswith(b"TIME ") and msg.endswith(b"\n")
        p = SensorPacket(1, 1, True, True, (0, 0, 1), (0, 0, 0), 24, 1010, 23, 10)
        rocket.sendto(fr.encode_sensor(p), ground)
        end = time.monotonic() + 3
        while time.monotonic() < end and core.store.stats.sensor_rx < 1:
            core.pump()
            time.sleep(0.02)
        assert core.link.state == LinkState.CONNECTED
        assert not core.simulated
    finally:
        core.link.disconnect()
        rocket.close()
