#pragma once

static const char dustCsvHeader[] =
    "Elapsed_s,Timestamp_ISO8601,Monitor_ID,DustDensity_ug_m3";

template <typename Destination>
void writeDustCsvRow(
    Destination& destination,
    unsigned long elapsedSeconds,
    const char* timestamp,
    const char* monitorId,
    float dustDensity
) {
  destination.print(elapsedSeconds);
  destination.print(',');
  destination.print(timestamp);
  destination.print(',');
  destination.print(monitorId);
  destination.print(',');
  destination.print(dustDensity, 1);
  destination.println();
}
