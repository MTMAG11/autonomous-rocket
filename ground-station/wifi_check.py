"""Run while joined to RocketAvionics.  Writes wifi_check.txt for later troubleshooting."""
import socket
import subprocess
import time
from pathlib import Path

from groundstation.comms.serial_link import time_message
from groundstation.protocol.parser import PacketParser

lines = []


def say(text):
    print(text)
    lines.append(str(text))


def run(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True, errors="replace").stdout


say("--- Wi-Fi ---")
say("\n".join(x for x in run("netsh", "wlan", "show", "interfaces").splitlines()
              if any(k in x for k in ("SSID", "State", "Signal")) and "BSSID" not in x))
say("--- ping 192.168.4.1 ---")
say(run("ping", "-n", "3", "192.168.4.1"))

say("--- telemetry, 10 seconds ---")
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("", 0))
sock.settimeout(0.2)
parser = PacketParser()
datagrams = packets = 0
errors = set()
end = time.monotonic() + 10
next_hello = 0.0
while time.monotonic() < end:
    try:
        if time.monotonic() >= next_hello:
            next_hello = time.monotonic() + 2
            sock.sendto(time_message(), ("192.168.4.1", 4210))
        data, _ = sock.recvfrom(2048)
        datagrams += 1
        packets += len(parser.feed(data))
    except socket.timeout:
        pass
    except OSError as e:
        errors.add(str(e))
        time.sleep(0.2)
say(f"datagrams received: {datagrams}, valid packets: {packets}")
say(f"errors: {errors or 'none'}")

Path(__file__).with_name("wifi_check.txt").write_text("\n".join(lines), encoding="utf-8")
input("\nSaved to wifi_check.txt. Press Enter to close.")
