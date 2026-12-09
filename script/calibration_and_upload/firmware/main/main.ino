//--------------Main Firmware------------------
// Sand Blasting Dust Monitor - Units 01-04 (single sketch)
// Firmware for Sharp GP2Y1010AU0F + Arduino Data Logger Shield V1.0 (SD + RTC DS1307)
// Power Supply: 2x4 18650 1500mAh (parallel) + 1x4 Boost MT3608 3-6V→5V 8W
// Runtime: ~30-35 hours continuous (22.2Wh / 0.475W avg draw)
// Spec: Assembly_Guide.md, BOM_SandBlasting_Monitor_v3.md
// Procurement: Receipt 587026529073530675 (7 Nov 2026, CNC STORE BANDUNG)

//--------------Libraries------------------
#include <Wire.h>
#include <RTClib.h>
#include <SD.h>
#include <SPI.h>
#include "csvLogger.h"
#include "sampling.h"

//--------------Pin Configuration-------------
const byte ledPin = 7;
const byte adcPin = A0;
const byte sdCsPin = 10;

//--------------Timing------------------------
const unsigned long sensorSampleInterval = 10;
const unsigned long outputInterval = 1000;
const unsigned long baudRate = 9600;
const float adcReferenceVoltage = 5.0;
const float dustSensitivity = 170.0;
const uint8_t monitorUnitId = 3; // Select 1-4 before uploading to each physical monitor.
const uint8_t unitIndex = monitorUnitId - 1;
const char* const monitorIds[] = {"Unit 01", "Unit 02", "Unit 03", "Unit 04"};
const float sensorZeroVoltages[] = {
  0.4248,     // Unit 01: median ADC 87, calibrated 2026-12-04.
  0.3467,     // Unit 02: median ADC 71, calibrated 2026-12-04.
  0.4053,     // Unit 03: median ADC 83, calibrated 2026-12-04.
  0.5615      // Unit 04: median ADC 115, calibrated 2026-12-04 after warm-up.
};
const bool sensorCalibratedByUnit[] = {true, true, true, true};
static_assert(monitorUnitId >= 1 && monitorUnitId <= 4, "monitorUnitId must be between 1 and 4");
const char* const monitorId = monitorIds[unitIndex];
const float sensorZeroVoltage = sensorZeroVoltages[unitIndex];
const bool sensorCalibrated = sensorCalibratedByUnit[unitIndex];

//--------------RTC & SD CARD-----------------
RTC_DS1307 rtc;
File logFile;
char logFileName[13] = "";
bool rtcAvailable = false;
bool sdAvailable = false;
unsigned long lastSensorSampleAt = 0;
unsigned long lastOutputAt = 0;
unsigned long measurementStartedAt = 0;
DustSampleAccumulator dustSamples;

//--------------Setup-------------------------
void setup() {
  Serial.begin(baudRate);
  delay(100);

  if (!sensorCalibrated) {
    Serial.print(F("ERROR,CALIBRATION_REQUIRED,"));
    Serial.println(monitorId);
    while (true) {
      delay(1000);
    }
  }

  //--------------Setup Pins------------------
  pinMode(ledPin, OUTPUT);
  digitalWrite(ledPin, HIGH);
  pinMode(sdCsPin, OUTPUT);  // Prevent SD conflict

  //--------------RTC-------------------------
  rtcAvailable = rtc.begin();
  if (rtcAvailable) {
    const DateTime buildTime(F(__DATE__), F(__TIME__));
    if (!rtc.isrunning() || rtc.now().unixtime() < buildTime.unixtime()) {
      rtc.adjust(buildTime);
    }
  }

  //--------------SD Card---------------------
  sdAvailable = SD.begin(sdCsPin);
  if (sdAvailable) {
    initLogFile();
  } else {
    Serial.println(F("ERROR,SD_INIT_FAILED"));
  }

  Serial.println(dustCsvHeader);
  measurementStartedAt = millis();
  lastSensorSampleAt = measurementStartedAt;
  lastOutputAt = measurementStartedAt;
}

//--------------Main Loop---------------------
void loop() {
  const unsigned long now = millis();
  if (now - lastSensorSampleAt >= sensorSampleInterval) {
    lastSensorSampleAt = now;
    dustSamples.add(readDustSensor());
  }

  const unsigned long outputNow = millis();
  if (outputNow - lastOutputAt >= outputInterval) {
    lastOutputAt += outputInterval;
    if (outputNow - lastOutputAt >= outputInterval) {
      lastOutputAt = outputNow;
    }
    reportDustAverage();
  }
}

void reportDustAverage() {
  float averageRaw = 0.0f;
  if (!dustSamples.takeAverage(averageRaw)) {
    Serial.println(F("ERROR,NO_DUST_SAMPLES"));
    return;
  }

  const float voltage = averageRaw * (adcReferenceVoltage / 1024.0);
  float dustDensity = (voltage - sensorZeroVoltage) * dustSensitivity;
  if (dustDensity < 0) {
    dustDensity = 0;
  }

  char timestamp[21];
  if (rtcAvailable) {
    const DateTime now = rtc.now();
    snprintf(timestamp, sizeof(timestamp), "%04d-%02d-%02dT%02d:%02d:%02d",
      now.year(), now.month(), now.day(),
      now.hour(), now.minute(), now.second());
  } else {
    strcpy(timestamp, "RTC_UNAVAILABLE");
  }

  const unsigned long elapsedSeconds =
      (millis() - measurementStartedAt) / 1000UL;
  writeDustCsvRow(Serial, elapsedSeconds, timestamp, monitorId, dustDensity);
  logSample(elapsedSeconds, timestamp, dustDensity);
}
