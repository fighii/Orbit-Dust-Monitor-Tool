#pragma once

#include <stdint.h>

// Rejects brief sensor spikes/ripples using a 5-sample median pre-filter
// followed by a min/max trimmed mean over the output interval.
class DustSampleAccumulator {
 public:
  void add(uint16_t sample) {
    window_[windowCount_++] = sample;
    if (windowCount_ == kWindowSize) {
      const uint16_t med = median5(window_);
      windowCount_ = 0;
      accumulate(med);
    }
  }

  bool takeAverage(float& average) {
    if (count_ == 0 && windowCount_ > 0) {
      uint32_t partial = 0;
      for (uint8_t i = 0; i < windowCount_; ++i) {
        partial += window_[i];
      }
      average = static_cast<float>(partial) / windowCount_;
      windowCount_ = 0;
      return true;
    }
    if (count_ == 0) {
      return false;
    }

    if (count_ >= 4) {
      average = static_cast<float>(total_ - minVal_ - maxVal_) / (count_ - 2);
    } else {
      average = static_cast<float>(total_) / count_;
    }

    total_ = 0;
    count_ = 0;
    minVal_ = 0xFFFF;
    maxVal_ = 0;
    windowCount_ = 0;
    return true;
  }

 private:
  static const uint8_t kWindowSize = 5;

  void accumulate(uint16_t value) {
    total_ += value;
    if (value < minVal_) {
      minVal_ = value;
    }
    if (value > maxVal_) {
      maxVal_ = value;
    }
    ++count_;
  }

  static uint16_t median5(uint16_t* v) {
    for (uint8_t i = 1; i < kWindowSize; ++i) {
      const uint16_t key = v[i];
      uint8_t j = i;
      while (j > 0 && v[j - 1] > key) {
        v[j] = v[j - 1];
        --j;
      }
      v[j] = key;
    }
    return v[kWindowSize / 2];
  }

  uint32_t total_ = 0;
  uint16_t count_ = 0;
  uint16_t minVal_ = 0xFFFF;
  uint16_t maxVal_ = 0;
  uint16_t window_[kWindowSize] = {};
  uint8_t windowCount_ = 0;
};
