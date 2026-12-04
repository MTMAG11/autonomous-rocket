#include <Arduino.h>
#include <Wire.h>
#include <SPI.h>
#include <SD.h>
#include <math.h>
#include <time.h>
#include <WiFi.h>
#include <WiFiUdp.h>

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
// Log file naming: the ESP32 has no clock of its own. It starts logging to
// LOG###.CSV, and if the ground station sends the computer's time over serial
// ("TIME <local epoch seconds>"), the file is renamed once to the date and time
// the board STARTED, e.g. /2026-12-03_14-25-01.CSV. With no computer attached
// the file keeps its LOG### name. Logging never waits for the time.
//
// Wi-Fi: the ESP32 creates its own network (no router or internet needed).
// The ground station sends the time to 192.168.4.1:4210 every few seconds and
// telemetry is sent back to whoever did that. All Wi-Fi work runs in its own
// task on the other core; the logging loop only drops frames into a queue and
// never waits on it. SD card access stays in the logging loop only.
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

// ---- Wi-Fi (change the password if you like: 8+ characters) ----
const char* WIFI_SSID = "RocketAvionics";
const char* WIFI_PASSWORD = "rocket-pad-check";
const uint16_t UDP_PORT = 4210;
const uint32_t CLIENT_TIMEOUT_MS = 10000;  // stop sending if the ground goes quiet

// ---- config ----
const uint32_t LOG_INTERVAL_US = 20000;   // 50 Hz
const uint32_t GAP_THRESHOLD_US = 30000;
const uint32_t FLUSH_INTERVAL = 250;      // samples
const uint32_t STATUS_INTERVAL_MS = 1000;
const uint32_t I2C_SPEED = 100000;
const float SEA_LEVEL_HPA = 1013.25f;
const char FW_VERSION[8] = {'T','E','L','-','0','.','2',0};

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
char logFilename[40] = {0};
bool logRenamed = false;
char rxLine[24] = {0};
uint8_t rxLen = 0;

struct Frame { uint8_t len; uint8_t data[64]; };
QueueHandle_t txQueue = nullptr;          // logging loop -> Wi-Fi task
volatile uint32_t pendingEpoch = 0;       // time received from the ground
volatile bool wifiClient = false;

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

// Send one frame over USB and Wi-Fi. Never blocks: drops it if there is no room.
void sendFrame(uint8_t type, const uint8_t* payload, uint8_t len) {
  uint8_t buf[64];
  const size_t total = 2 + 3 + len + 2;
  if (total > sizeof(buf)) return;
  buf[0] = 0xA5; buf[1] = 0x5A;
  buf[2] = 1;  // version
  buf[3] = type;
  buf[4] = len;
  memcpy(buf + 5, payload, len);
  uint16_t c = crc16(buf + 2, 3 + len);
  buf[5 + len] = c & 0xFF;
  buf[6 + len] = c >> 8;
  if (Serial.availableForWrite() >= (int)total) Serial.write(buf, total);

  if (wifiClient && txQueue) {
    Frame f;
    f.len = total;
    memcpy(f.data, buf, total);
    xQueueSend(txQueue, &f, 0);  // zero wait: a full queue drops the frame
  }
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

void wifiTask(void*);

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

  // Wi-Fi last, so logging is ready first. A failure here changes nothing else.
  txQueue = xQueueCreate(32, sizeof(Frame));
  WiFi.mode(WIFI_AP);
  if (txQueue && WiFi.softAP(WIFI_SSID, WIFI_PASSWORD)) {
    xTaskCreatePinnedToCore(wifiTask, "wifi", 4096, nullptr, 1, nullptr, 0);
  }

  previousSampleUs = micros();
  lastStatusMs = millis();
}

// Rename the open log to the boot date/time. Runs at most once per boot.
void renameLog(uint32_t nowEpoch) {
  time_t startedAt = (time_t)(nowEpoch - millis() / 1000);
  struct tm t;
  gmtime_r(&startedAt, &t);  // the epoch sent is already local time

  char base[32];
  strftime(base, sizeof(base), "/%Y-%m-%d_%H-%M-%S", &t);
  char target[40];
  snprintf(target, sizeof(target), "%s.CSV", base);
  for (int i = 2; SD.exists(target) && i < 100; i++) {
    snprintf(target, sizeof(target), "%s_%d.CSV", base, i);  // never overwrite
  }

  logFile.close();
  if (!SD.exists(target) && SD.rename(logFilename, target)) {
    strncpy(logFilename, target, sizeof(logFilename) - 1);
  }
  logFile = SD.open(logFilename, FILE_APPEND);  // old name if the rename failed
  logOpen = (bool)logFile;
  logRenamed = true;
}

// "TIME <local epoch seconds>" from either USB or Wi-Fi.
void handleLine(const char* line) {
  if (strncmp(line, "TIME ", 5) != 0) return;
  uint32_t epoch = strtoul(line + 5, nullptr, 10);
  if (epoch > 1700000000UL) pendingEpoch = epoch;
}

// Wi-Fi task: the only code that touches the network.
void wifiTask(void*) {
  WiFiUDP udp;
  udp.begin(UDP_PORT);
  IPAddress clientIp;
  uint16_t clientPort = 0;
  uint32_t lastHeard = 0;
  Frame f;

  for (;;) {
    if (udp.parsePacket() > 0) {
      char msg[24];
      int n = udp.read(msg, sizeof(msg) - 1);
      if (n > 0) {
        msg[n] = 0;
        if (strncmp(msg, "TIME ", 5) == 0) {
          clientIp = udp.remoteIP();
          clientPort = udp.remotePort();
          lastHeard = millis();
          wifiClient = true;
          handleLine(msg);
        }
      }
    }
    if (wifiClient && millis() - lastHeard > CLIENT_TIMEOUT_MS) wifiClient = false;

    while (xQueueReceive(txQueue, &f, 0) == pdTRUE) {
      if (wifiClient && udp.beginPacket(clientIp, clientPort)) {
        udp.write(f.data, f.len);
        udp.endPacket();
      }
    }
    vTaskDelay(pdMS_TO_TICKS(5));
  }
}

// Non-blocking read of the one optional message over USB.
void readTimeMessage() {
  for (int budget = 32; budget > 0 && Serial.available() > 0; budget--) {
    char c = (char)Serial.read();
    if (c == '\n') {
      rxLine[rxLen] = 0;
      rxLen = 0;
      handleLine(rxLine);
    } else if (rxLen < sizeof(rxLine) - 1) {
      rxLine[rxLen++] = c;
    } else {
      rxLen = 0;  // overlong garbage: discard
    }
  }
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

  readTimeMessage();
  if (pendingEpoch && logOpen && !logRenamed) renameLog(pendingEpoch);
}
