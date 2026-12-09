//--------------Dust Sensor------------------

uint16_t readDustSensor() {
  digitalWrite(ledPin, LOW);
  delayMicroseconds(280);

  uint16_t raw = analogRead(adcPin);
  delayMicroseconds(40);
  digitalWrite(ledPin, HIGH);
  delayMicroseconds(9680);

  return raw;
}
