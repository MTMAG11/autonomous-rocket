"""USB serial transport (pyserial).  Reads raw bytes only; the parser lives elsewhere."""
from __future__ import annotations

import threading

from .base import Transport, TransportState


def list_ports() -> list[str]:
    try:
        from serial.tools import list_ports as lp
    except ImportError:
        return []
    return [p.device for p in lp.comports()]


class SerialTransport(Transport):
    name = "USB Serial"

    def __init__(self, port: str, baud: int = 115200) -> None:
        super().__init__()
        self.port, self.baud = port, baud
        self.name = f"USB Serial {port}"
        self._ser = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def open(self) -> bool:
        try:
            import serial
        except ImportError:
            self.last_error = "pyserial not installed (pip install pyserial)"
            self._set_state(TransportState.FAILED)
            return False
        try:
            ser = serial.serial_for_url(self.port, baudrate=self.baud, timeout=0.05, do_not_open=True)
            # Keep DTR/RTS low before opening: many ESP32 boards reset when they toggle.
            ser.dtr = False
            ser.rts = False
            ser.open()
        except Exception as e:  # port busy (Arduino Serial Monitor?), missing, permission...
            self.last_error = str(e)
            self._set_state(TransportState.FAILED)
            return False
        self._ser = ser
        self._stop.clear()
        self._set_state(TransportState.OPEN)
        self._thread = threading.Thread(target=self._run, name="serial-rx", daemon=True)
        self._thread.start()
        return True

    def _run(self) -> None:
        ser = self._ser
        while not self._stop.is_set():
            try:
                data = ser.read(max(1, ser.in_waiting))
            except Exception as e:  # device unplugged
                self.last_error = str(e)
                self._set_state(TransportState.FAILED)
                return
            if data:
                self._push(data)

    def close(self) -> None:
        self._stop.set()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=1)
        if self._ser:
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None
        if self._state != TransportState.FAILED:
            self._set_state(TransportState.CLOSED)
