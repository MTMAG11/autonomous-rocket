# Engineering Logbook

## December 3–6, 2026 — Avionics logging and ground station

This week I spent most of my time getting the avionics and ground-station software closer to working as one system.

On the hardware side, I continued working on the ESP32 avionics assembly with the ICM42688-P, BMP388, and SD-card module on the protoboard. I also worked through the battery and boost-converter wiring. I was checking what happened with USB connected versus battery power and trying to understand the SD-card status LED. After looking at the card, I found 18 CSV files on it. That suggests the logger had been creating files, but it does not prove that every file contains valid data or that the system is reliable over a long run. I still need to inspect the actual files.

I also made a significant update to the ground station. The ESP32 creates its own Wi-Fi network and acts as the access point; my computer connects directly to that network. During that connection, the computer provides the current date and time to the ESP32. This is a one-time clock synchronization step: the computer only needs to connect once to set the ESP32's date and time, and the wireless connection is not required to remain active afterward. If the computer does not connect, the ESP32 does not receive that date/time update. I have not documented the exact application-level message or transport used for the time transfer here, so I am not specifying that implementation detail. I added wireless support alongside the existing USB/serial path, and added a flight-log report viewer that can turn a CSV log into an HTML report. The firmware and ground-station protocol were updated to support the new connection. The SD card remains the main record, and the ground station is not supposed to be required for the avionics to keep logging.

The repository now contains several sensor CSV logs from December 3, along with a generated report. These are bench/logging records, not evidence of a rocket flight or a validated flight system.

### Current status

- ESP32, IMU, barometer, and SD-card hardware are assembled for bench testing.
- SD-card file creation has been observed, but the saved data still needs a proper review.
- USB/serial and Wi-Fi ground-station support have been added in software.
- A CSV-to-HTML flight-log report tool has been added.
- Battery/boost-converter power behavior still needs to be checked carefully.
- No flight-readiness or autonomous-flight capability is established by this work.

### Next things to verify

1. Inspect the December 3 CSV files and confirm which ones contain complete, usable sensor data.
2. Repeat a controlled bench logging test and compare the resulting data with the expected sensor behavior.
3. Test the ground-station connection and log viewer separately from any flight activity.
4. Verify the power arrangement and document the final wiring only after it has been checked.
5. Keep the next mechanical fit-check and the software/bench-test evidence separate in the project status.
