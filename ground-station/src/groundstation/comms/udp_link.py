"""Wi-Fi (UDP) transport.  The rocket is the access point; join its network first.

We send the clock periodically (it also tells the rocket where to send telemetry)
and receive frames back.  The flight computer never depends on this.
"""
from __future__ import annotations

import socket
import threading
import time

from .base import Transport, TransportState
from .serial_link import time_message

ROCKET_IP = "192.168.4.1"
ROCKET_PORT = 4210
HELLO_EVERY_S = 2.0


class UdpTransport(Transport):
    def __init__(self, host: str = ROCKET_IP, port: int = ROCKET_PORT) -> None:
        super().__init__()
        self.addr = (host, port)
        self.name = f"Wi-Fi {host}:{port}"
        self._sock: socket.socket | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def open(self) -> bool:
        try:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._sock.bind(("", 0))
            self._sock.settimeout(0.1)
        except OSError as e:
            self.last_error = str(e)
            self._set_state(TransportState.FAILED)
            return False
        self._stop.clear()
        self._set_state(TransportState.OPEN)
        self._thread = threading.Thread(target=self._run, name="udp-rx", daemon=True)
        self._thread.start()
        return True

    def _run(self) -> None:
        sock = self._sock
        next_hello = 0.0
        while not self._stop.is_set():
            if time.monotonic() >= next_hello:
                next_hello = time.monotonic() + HELLO_EVERY_S
                try:
                    sock.sendto(time_message(), self.addr)
                except OSError as e:  # not joined to the rocket's network yet: keep trying
                    self.last_error = str(e)
            try:
                data, sender = sock.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError as e:  # e.g. Windows "connection reset" while rocket is off
                self.last_error = str(e)
                time.sleep(0.1)
                continue
            if sender[0] == self.addr[0]:
                self._push(data)

    def close(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1)
        if self._sock:
            self._sock.close()
            self._sock = None
        self._set_state(TransportState.CLOSED)
