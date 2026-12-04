# Telemetry protocol v1 (emitted by `sensor_telemetry_v1`)

Telemetry is rocket -> ground. The flight computer never needs anything from the ground,
so losing the link cannot affect it. The one optional ground -> rocket message is the
text line `TIME <local epoch seconds>\n` (sent over USB or Wi-Fi every few seconds), used once per boot to
rename the SD log to the boot date/time. All integers/floats are little-endian.

```
SYNC(2: A5 5A) | version(1) = 1 | type(1) | length(1) | payload | CRC16(2)
```
CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF) over `version..payload`.

## SENSOR (type 1, 47 bytes payload, up to 50 Hz, may be decimated)
`u32 t_ms, u16 seq, u8 flags, f32 ax ay az (g), f32 gx gy gz (deg/s), f32 imu_temp_c, f32 pressure_hpa, f32 bmp_temp_c, f32 altitude_m`
flags: bit0 imu_ok, bit1 bmp_ok. `seq` increments per sensor packet (wraps at 65535); the
ground station derives packet loss from gaps. Fields match `sensor_logger_v1` CSV columns.

## STATUS (type 2, 28 bytes payload, 1 Hz)
`u32 uptime_ms, u8 flags, u8 known, char[8] fw_version, u32 imu_failures, u32 bmp_failures, u32 timing_gaps, u16 battery_mv`
flags/known bits: 0 imu_ok, 1 bmp_ok, 2 sd_ok, 3 logging_active.
A flag counts only if its `known` bit is set; otherwise the ground station shows UNVERIFIED
(never assumes OK). `battery_mv = 0xFFFF` means "no measurement exists".

## Receiver rules
Bad version/type/length, CRC mismatch, and non-finite values are counted and dropped; the parser
resyncs on the next SYNC. Staleness uses ground-side receive time, not the rocket clock.

## Wi-Fi (UDP)
The ESP32 is the access point `RocketAvionics` at 192.168.4.1. The ground station sends the
`TIME` line to UDP port 4210; the rocket sends one frame per datagram back to that sender and
stops after 10 s without hearing from it.
