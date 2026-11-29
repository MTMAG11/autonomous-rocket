"""Connection manager: owns a transport, tracks link liveness, auto-reconnects.

GUI independent.  Call `tick(now)` periodically from any loop.
"""
from __future__ import annotations

import enum
import time
from typing import Callable

from .base import Transport, TransportState


class LinkState(enum.Enum):
    DISCONNECTED = "DISCONNECTED"  # no transport open
    CONNECTING = "CONNECTING"  # open, nothing received yet
    CONNECTED = "CONNECTED"  # valid packets arriving
    STALE = "STALE"  # transport open, packets stopped arriving
    LOST = "LOST"  # transport failed after being connected; retrying


class ConnectionManager:
    STALE_AFTER_S = 1.0
    BACKOFF_S = (0.5, 1, 2, 4, 5)

    def __init__(self, factory: Callable[[], Transport] | None = None) -> None:
        self._factory = factory
        self.transport: Transport | None = None
        self.auto_reconnect = True
        self.state = LinkState.DISCONNECTED
        self.last_packet_at: float | None = None  # monotonic
        self.ever_connected = False
        self.reconnect_attempts = 0
        self.messages: list[tuple[float, str]] = []  # (wall time, text)
        self._user_closed = True
        self._next_attempt = 0.0

    def log(self, msg: str) -> None:
        self.messages.append((time.time(), msg))
        del self.messages[:-200]

    def connect(self, factory: Callable[[], Transport] | None = None) -> None:
        if factory:
            self._factory = factory
        if self._factory is None:
            raise RuntimeError("no transport factory configured")
        self.disconnect()
        self._user_closed = False
        self.reconnect_attempts = 0
        self.ever_connected = False
        self.last_packet_at = None
        self._try_open()

    def disconnect(self) -> None:
        was_open = self.transport is not None
        self._user_closed = True
        if self.transport:
            self.transport.close()
        self.transport = None
        self.state = LinkState.DISCONNECTED
        if was_open:
            self.log("disconnected by user")

    def _try_open(self) -> None:
        self.transport = self._factory()  # fresh transport each attempt
        if self.transport.open():
            self.state = LinkState.CONNECTING if not self.ever_connected else LinkState.LOST
            self.log(f"{self.transport.name}: opened")
        else:
            self.log(f"{self.transport.name}: open failed ({self.transport.last_error})")
            self.transport = None
            self._schedule_retry()

    def _schedule_retry(self) -> None:
        delay = self.BACKOFF_S[min(self.reconnect_attempts, len(self.BACKOFF_S) - 1)]
        self._next_attempt = time.monotonic() + delay
        self.reconnect_attempts += 1
        self.state = LinkState.LOST if self.ever_connected else LinkState.DISCONNECTED

    def note_packet(self, now: float) -> None:
        if self.state != LinkState.CONNECTED:
            self.log("link restored" if self.ever_connected else "link established")
        self.last_packet_at = now
        self.ever_connected = True
        self.reconnect_attempts = 0
        self.state = LinkState.CONNECTED

    def tick(self, now: float) -> LinkState:
        if self._user_closed:
            return self.state
        t = self.transport
        if t is not None and t.state in (TransportState.FAILED, TransportState.CLOSED):
            self.log("transport lost: " + (t.last_error or "closed"))
            t.close()
            self.transport = t = None
            self._schedule_retry()
        if t is None:
            if self.auto_reconnect and now >= self._next_attempt:
                self.log(f"reconnect attempt {self.reconnect_attempts}")
                self._try_open()
            return self.state
        if self.last_packet_at is not None and now - self.last_packet_at > self.STALE_AFTER_S:
            if self.state == LinkState.CONNECTED:
                self.log("no packets received: data is STALE")
            self.state = LinkState.STALE
        return self.state

    @property
    def data_is_live(self) -> bool:
        return self.state == LinkState.CONNECTED
