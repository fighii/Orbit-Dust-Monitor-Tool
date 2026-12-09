//--------------RTC & SD CARD------------------

void initLogFile() {
  // Format 8.3 FAT (8 karakter + .CSV): U<unit><MM><DD><NN>.CSV
  // Contoh: U1120701.CSV = Unit 01, 7 Desember (1207), sesi ke-01.
  // File lama di kartu SD tidak pernah tertimpa (nomor urut 01..99 per hari).
  uint8_t month = 0;
  uint8_t day = 0;
  if (rtcAvailable) {
    const DateTime now = rtc.now();
    if (now.month() >= 1 && now.month() <= 12 && now.day() >= 1 && now.day() <= 31) {
      month = now.month();
      day = now.day();
    }
  }

  for (uint8_t seq = 1; seq <= 99; ++seq) {
    snprintf(logFileName, sizeof(logFileName), "U%u%02u%02u%02u.CSV",
             monitorUnitId, month, day, seq);
    if (!SD.exists(logFileName)) {
      logFile = SD.open(logFileName, FILE_WRITE);
      if (logFile) {
        logFile.println(dustCsvHeader);
        logFile.flush();
        logFile.close();
        return;
      }
      Serial.println(F("ERROR,SD_WRITE_FAILED"));
      sdAvailable = false;
      return;
    }
  }
  Serial.println(F("ERROR,SD_FILE_LIMIT"));
  sdAvailable = false;
}

void logSample(
    unsigned long elapsedSeconds,
    const char* timestamp,
    float dustDensity
) {
  if (!sdAvailable) {
    return;
  }

  logFile = SD.open(logFileName, FILE_WRITE);
  if (!logFile) {
    Serial.println(F("ERROR,SD_WRITE_FAILED"));
    sdAvailable = false;
    return;
  }

  writeDustCsvRow(logFile, elapsedSeconds, timestamp, monitorId, dustDensity);
  logFile.flush();
  logFile.close();
}
