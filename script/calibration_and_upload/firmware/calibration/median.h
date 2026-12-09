#ifndef CALIBRATION_MEDIAN_H
#define CALIBRATION_MEDIAN_H

#include <stdint.h>

inline uint16_t medianOf(uint16_t* values, uint8_t count) {
  for (uint8_t i = 1; i < count; ++i) {
    const uint16_t value = values[i];
    uint8_t position = i;
    while (position > 0 && values[position - 1] > value) {
      values[position] = values[position - 1];
      --position;
    }
    values[position] = value;
  }

  if (count % 2 == 0) {
    const uint32_t middleSum =
      static_cast<uint32_t>(values[count / 2 - 1]) + values[count / 2];
    return static_cast<uint16_t>((middleSum + 1) / 2);
  }

  return values[count / 2];
}

#endif
