// Orbit Dust Monitor - sensor calibration sketch (GP2Y1010AU0F).
// Output format of the final block (Sample / MedianADC / BaselineVoltage) is unchanged.
// Added: optional warm-up (patched by the Orbit tool) and LIVE progress lines.
#include "median.h"

const byte ledPin = 7;
const byte adcPin = A0;
const uint8_t sampleCount = 60;
const unsigned long sampleInterval = 1000;
const unsigned long sensorSampleInterval = 10;
const unsigned long warmupSeconds = 0;
const float adcReferenceVoltage = 5.0;

uint16_t samples[sampleCount];
uint16_t sortedSamples[sampleCount];

void setup() {
  Serial.begin(9600);
  pinMode(ledPin, OUTPUT);
  digitalWrite(ledPin, HIGH);

  runWarmup();

  Serial.println(F("Keep the sensor in clean, filtered air for 60 seconds."));
  const unsigned long calibrationStartedAt = millis();
  unsigned long lastSensorSampleAt = calibrationStartedAt;
  for (uint8_t i = 0; i < sampleCount; ++i) {
    const unsigned long sampleTime = calibrationStartedAt +
      static_cast<unsigned long>(i + 1) * sampleInterval;
    uint32_t total = 0;
    uint16_t count = 0;
    while (static_cast<long>(millis() - sampleTime) < 0) {
      const unsigned long now = millis();
      if (now - lastSensorSampleAt >= sensorSampleInterval) {
        lastSensorSampleAt = now;
        total += readDustSensor();
        ++count;
      }
    }

    if (count == 0) {
      Serial.println(F("ERROR,NO_CALIBRATION_SAMPLES"));
      return;
    }
    samples[i] = static_cast<uint16_t>((total + count / 2) / count);
    Serial.print(F("LIVE,"));
    Serial.print(i + 1);
    Serial.print(',');
    Serial.println(samples[i]);
  }

  for (uint8_t i = 0; i < sampleCount; ++i) {
    sortedSamples[i] = samples[i];
  }
  const uint16_t medianRaw = medianOf(sortedSamples, sampleCount);
  const float medianVoltage = medianRaw * (adcReferenceVoltage / 1024.0);

  Serial.println(F("Sample,AverageADC"));
  for (uint8_t i = 0; i < sampleCount; ++i) {
    Serial.print(i + 1);
    Serial.print(',');
    Serial.println(samples[i]);
  }
  Serial.print(F("MedianADC,"));
  Serial.println(medianRaw);
  Serial.print(F("BaselineVoltage,"));
  Serial.println(medianVoltage, 4);
}

void loop() {}

// Keeps the LED pulsing (sensor at working temperature) before measuring.
void runWarmup() {
  if (warmupSeconds == 0) {
    return;
  }
  const unsigned long startedAt = millis();
  unsigned long lastSampleAt = startedAt;
  unsigned long lastReportAt = startedAt;
  while (millis() - startedAt < warmupSeconds * 1000UL) {
    const unsigned long now = millis();
    if (now - lastSampleAt >= sensorSampleInterval) {
      lastSampleAt = now;
      readDustSensor();
    }
    if (now - lastReportAt >= 1000UL) {
      lastReportAt = now;
      Serial.print(F("WARMUP,"));
      Serial.println(warmupSeconds - (now - startedAt) / 1000UL);
    }
  }
}

uint16_t readDustSensor() {
  digitalWrite(ledPin, LOW);
  delayMicroseconds(280);
  const uint16_t raw = analogRead(adcPin);
  delayMicroseconds(40);
  digitalWrite(ledPin, HIGH);
  delayMicroseconds(9680);
  return raw;
}
