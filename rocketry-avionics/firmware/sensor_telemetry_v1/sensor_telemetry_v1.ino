#include <Arduino.h>
#include <Wire.h>
#include <SPI.h>
#include <SD.h>
#include <math.h>

#include <Adafruit_BMP3XX.h>
#include "ICM42688.h"

// =====================================
// SENSOR TELEMETRY V1
// Based on sensor_logger_v1. Same 50 Hz sampling and SD CSV format, plus
// binary telemetry over USB serial for the ground station
// (see ground-station/docs/protocol.md).
//
// Differences from sensor_logger_v1:
//  * Does NOT halt on init failure. A failed IMU / BMP388 / SD card is reported
//    to the ground station as failed and the rest keeps running.
//  * Runs until powered off (no 60 s limit).
//  * Both sensors on ONE I2C bus (SDA 21 / SCL 22).
//  * Serial carries binary frames only (no text), 115200 baud.
//
// Safety rule: SD logging and sampling always come first. Telemetry is
// skipped (never waited on) if the serial TX buffer is full.
// =====================================

// ---- pins ----
#define I2C_SDA 21
#define I2C_SCL 22
#define IMU_ADDRESS 0x69
#define BMP_ADDRESS_A 0x77
#define BMP_ADDRESS_B 0x76  // fallback: SDO tied to GND gives 0x76

#define SD_CS   5
#define SD_SCK  18
#define SD_MISO 19
#define SD_MOSI 23

// ---- config ----
const uint32_t LOG_INTERVAL_US = 20000;   // 50 Hz
const uint32_t GAP_THRESHOLD_US = 30000;
const uint32_t FLUSH_INTERVAL = 250;      // samples
const uint32_t STATUS_INTERVAL_MS = 1000;
const uint32_t I2C_SPEED = 100000;
const float SEA_LEVEL_HPA = 1013.25f;
const char FW_VERSION[8] = {'T','E','L','-','0','.','1',0};

// ---- protocol constants ----
const uint8_t TYPE_SENSOR = 1;
const uint8_t TYPE_STATUS = 2;
const uint8_t F_IMU_OK = 0x01;
const uint8_t F_BMP_OK = 0x02;
const uint8_t S_IMU_OK = 0x01;
const uint8_t S_BMP_OK = 0x02;
const uint8_t S_SD_OK = 0x04;
const uint8_t S_LOGGING = 0x08;
const uint16_t BATTERY_UNAVAILABLE = 0xFFFF;  // no battery measurement exists

ICM42688 IMU(Wire, IMU_ADDRESS);
Adafruit_BMP3XX bmp;
File logFile;
char logFilename[20] = {0};

bool imuInit = false;
bool bmpInit = false;
bool sdInit = false;
bool logOpen = false;
bool lastWriteOk = false;

uint32_t sampleCount = 0;
uint16_t seq = 0;
uint32_t imuFailures = 0;
uint32_t bmpFailures = 0;
uint32_t timingGaps = 0;
uint32_t previousSampleUs = 0;
uint32_t lastStatusMs = 0;

// ---- CRC-16/CCITT-FALSE ----
uint16_t crc16(const uint8_t* d, size_t n) {
  uint16_t crc = 0xFFFF;
  for (size_t i = 0; i < n; i++) {
    crc ^= (uint16_t)d[i] << 8;
    for (int b = 0; b < 8; b++) {
      crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021) : (uint16_t)(crc << 1);
    }
  }
  return crc;
}

// Send one frame. Never blocks: drops the frame if the TX buffer lacks room.
void sendFrame(uint8_t type, const uint8_t* payload, uint8_t len) {
  uint8_t buf[64];
  const size_t total = 2 + 3 + len + 2;
  if (total > sizeof(buf)) return;
  if (Serial.availableForWrite() < (int)total) return;
  buf[0] = 0xA5; buf[1] = 0x5A;
  buf[2] = 1;  // version
  buf[3] = type;
  buf[4] = len;
  memcpy(buf + 5, payload, len);
  uint16_t c = crc16(buf + 2, 3 + len);
  buf[5 + len] = c & 0xFF;
  buf[6 + len] = c >> 8;
  Serial.write(buf, total);
}

// little-endian packing helpers (ESP32 is little-endian)
template <typename T> void put(uint8_t*& p, T v) { memcpy(p, &v, sizeof(T)); p += sizeof(T); }

void sendSensor(uint32_t tMs, bool imuOK, bool bmpOK, const float a[3], const float g[3],
                float imuT, float pressure, float bmpT, float alt) {
  uint8_t pl[47];
  uint8_t* p = pl;
  put<uint32_t>(p, tMs);
  put<uint16_t>(p, seq++);
  put<uint8_t>(p, (imuOK ? F_IMU_OK : 0) | (bmpOK ? F_BMP_OK : 0));
  for (int i = 0; i < 3; i++) put<float>(p, a[i]);
  for (int i = 0; i < 3; i++) put<float>(p, g[i]);
  put<float>(p, imuT);
  put<float>(p, pressure);
  put<float>(p, bmpT);
  put<float>(p, alt);
  sendFrame(TYPE_SENSOR, pl, sizeof(pl));
}

void sendStatus() {
  uint8_t pl[28];
  uint8_t* p = pl;
  uint8_t flags = (imuInit ? S_IMU_OK : 0) | (bmpInit ? S_BMP_OK : 0) |
                  (sdInit ? S_SD_OK : 0) | ((logOpen && lastWriteOk) ? S_LOGGING : 0);
  put<uint32_t>(p, millis());
  put<uint8_t>(p, flags);
  put<uint8_t>(p, S_IMU_OK | S_BMP_OK | S_SD_OK | S_LOGGING);  // all four are reported
  memcpy(p, FW_VERSION, 8); p += 8;
  put<uint32_t>(p, imuFailures);
  put<uint32_t>(p, bmpFailures);
  put<uint32_t>(p, timingGaps);
  put<uint16_t>(p, BATTERY_UNAVAILABLE);
  sendFrame(TYPE_STATUS, pl, sizeof(pl));
}

bool createLogFile() {
  for (int i = 0; i < 1000; i++) {
    snprintf(logFilename, sizeof(logFilename), "/LOG%03d.CSV", i);
    if (!SD.exists(logFilename)) {
      logFile = SD.open(logFilename, FILE_WRITE);
      return (bool)logFile;
    }
  }
  return false;
}

void setup() {
  Serial.begin(115200);
  delay(500);

  Wire.begin(I2C_SDA, I2C_SCL);
  Wire.setClock(I2C_SPEED);

  imuInit = (IMU.begin() == 1);

  bmpInit = bmp.begin_I2C(BMP_ADDRESS_A, &Wire) || bmp.begin_I2C(BMP_ADDRESS_B, &Wire);
  if (bmpInit) {
    bmp.setTemperatureOversampling(BMP3_OVERSAMPLING_2X);
    bmp.setPressureOversampling(BMP3_OVERSAMPLING_2X);
    bmp.setIIRFilterCoeff(BMP3_IIR_FILTER_COEFF_3);
  }

  SPI.begin(SD_SCK, SD_MISO, SD_MOSI, SD_CS);
  sdInit = SD.begin(SD_CS, SPI, 1000000);
  if (sdInit) {
    logOpen = createLogFile();
    if (logOpen) {
      logFile.println(
        "time_ms,sample,interval_us,imu_ok,bmp_ok,imu_status,"
        "accel_x_g,accel_y_g,accel_z_g,gyro_x_dps,gyro_y_dps,gyro_z_dps,"
        "imu_temp_c,pressure_hpa,bmp_temp_c,altitude_m");
      logFile.flush();
      lastWriteOk = true;
    }
  }

  previousSampleUs = micros();
  lastStatusMs = millis();
}

void writeValue(bool valid, float v, uint8_t prec) {
  if (valid) logFile.print(v, prec);
}

void loop() {
  uint32_t nowUs = micros();
  uint32_t elapsedUs = nowUs - previousSampleUs;
  if (elapsedUs < LOG_INTERVAL_US) return;
  previousSampleUs = nowUs;
  if (sampleCount > 0 && elapsedUs > GAP_THRESHOLD_US) timingGaps++;

  // ---- IMU ----
  float a[3] = {0, 0, 0}, g[3] = {0, 0, 0};
  float imuTemp = 0;
  int imuStatus = 0;
  bool imuOK = false;
  if (imuInit) {
    imuStatus = IMU.getAGT();
    imuOK = (imuStatus > 0);
    if (imuOK) {
      a[0] = IMU.accX(); a[1] = IMU.accY(); a[2] = IMU.accZ();
      g[0] = IMU.gyrX(); g[1] = IMU.gyrY(); g[2] = IMU.gyrZ();
      imuTemp = IMU.temp();
    } else {
      imuFailures++;
    }
  }

  // ---- BMP388 ----
  float pressure = 0, bmpTemp = 0, alt = 0;
  bool bmpOK = false;
  if (bmpInit) {
    bmpOK = bmp.performReading();
    if (bmpOK) {
      pressure = bmp.pressure / 100.0f;
      bmpTemp = bmp.temperature;
      if (pressure < 300.0f || pressure > 1250.0f) bmpOK = false;
    }
    if (bmpOK) {
      alt = 44330.0f * (1.0f - powf(pressure / SEA_LEVEL_HPA, 0.1903f));
    } else {
      bmpFailures++;
    }
  }

  uint32_t tMs = millis();

  // ---- SD log first (authoritative record) ----
  if (logOpen) {
    size_t n = 0;
    n += logFile.print(tMs); n += logFile.print(",");
    n += logFile.print(sampleCount); n += logFile.print(",");
    n += logFile.print(elapsedUs); n += logFile.print(",");
    n += logFile.print(imuOK ? 1 : 0); n += logFile.print(",");
    n += logFile.print(bmpOK ? 1 : 0); n += logFile.print(",");
    n += logFile.print(imuStatus); n += logFile.print(",");
    writeValue(imuOK, a[0], 4); logFile.print(",");
    writeValue(imuOK, a[1], 4); logFile.print(",");
    writeValue(imuOK, a[2], 4); logFile.print(",");
    writeValue(imuOK, g[0], 3); logFile.print(",");
    writeValue(imuOK, g[1], 3); logFile.print(",");
    writeValue(imuOK, g[2], 3); logFile.print(",");
    writeValue(imuOK, imuTemp, 2); logFile.print(",");
    writeValue(bmpOK, pressure, 2); logFile.print(",");
    writeValue(bmpOK, bmpTemp, 2); logFile.print(",");
    writeValue(bmpOK, alt, 2);
    n += logFile.println();
    lastWriteOk = (n > 0);
    if ((sampleCount + 1) % FLUSH_INTERVAL == 0) logFile.flush();
  }
  sampleCount++;

  // ---- telemetry (supplementary; may be dropped) ----
  sendSensor(tMs, imuOK, bmpOK, a, g, imuTemp, pressure, bmpTemp, alt);
  if (tMs - lastStatusMs >= STATUS_INTERVAL_MS) {
    lastStatusMs = tMs;
    sendStatus();
  }
}
