void setup() { Serial.begin(115200); }
void loop() {
  Serial.println("Hello from ESP32!");
  rgbLedWrite(48, 50, 0, 0); delay(500);
  rgbLedWrite(48, 0, 0, 50); delay(500);
}
