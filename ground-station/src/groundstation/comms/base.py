"""Transport interface.  Transports move raw bytes only: no packets, no GUI."""
from __future__ import annotations

import enum
import queue
import threading
from abc import ABC, abstractmethod


class TransportState(enum.Enum):
    CLOSED = "closed"
    OPEN = "open"
    FAILED = "failed"  # last open() failed or the device vanished


class Transport(ABC):
    """Implementations run their own I/O thread and push bytes into `rx`.

    A new transport (USB serial, UDP, BLE, radio) only has to implement this class.
    """

    #: True for synthetic data.  The core tags every packet with this.
    is_simulated: bool = False
    name: str = "transport"

    def __init__(self) -> None:
        self.rx: "queue.Queue[bytes]" = queue.Queue(maxsize=10000)
        self._state = TransportState.CLOSED
        self._lock = threading.Lock()
        self.last_error: str = ""

    @property
    def state(self) -> TransportState:
        return self._state

    def _set_state(self, s: TransportState) -> None:
        with self._lock:
            self._state = s

    def _push(self, data: bytes) -> None:
        try:
            self.rx.put_nowait(data)
        except queue.Full:  # consumer is behind: drop, never block the I/O thread
            pass

    @abstractmethod
    def open(self) -> bool:
        """Start I/O.  Return True on success; on failure set last_error and FAILED."""

    @abstractmethod
    def close(self) -> None:
        ...

    def write(self, data: bytes) -> None:  # ground -> rocket is not used (one-way link)
        raise NotImplementedError("link is one-way (rocket -> ground)")
