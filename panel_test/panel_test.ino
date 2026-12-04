#include <ESP32-HUB75-MatrixPanel-I2S-DMA.h>
#include <driver/gpio.h>

// Order: R1,G1,B1, R2,G2,B2, A,B,C,D,E(-1 = not used), LAT,OE,CLK
HUB75_I2S_CFG::i2s_pins pins = {4, 5, 6, 7, 15, 16, 18, 8, 9, 10, -1, 13, 17, 12};
const int usedPins[] = {4, 5, 6, 7, 15, 16, 18, 8, 9, 10, 13, 17, 12};

MatrixPanel_I2S_DMA *panel;

void showColor(const char *name, uint8_t r, uint8_t g, uint8_t b) {
  Serial.println(name);
  panel->fillScreenRGB888(r, g, b);
  delay(2000);
}

void setup() {
  Serial.begin(115200);
  HUB75_I2S_CFG config(64, 32, 1, pins);
  panel = new MatrixPanel_I2S_DMA(config);
  if (!panel->begin()) {
    Serial.println("Panel init FAILED");
    while (true) delay(1000);
  }
  // Tested on this wiring: text is garbled at the library default (3) and at 1, clear only at 0
  for (int pin : usedPins) gpio_set_drive_capability((gpio_num_t)pin, GPIO_DRIVE_CAP_0);
  panel->setBrightness8(60);  // low brightness (0-255) keeps the current low
  panel->setTextColor(panel->color565(255, 255, 255));
  Serial.println("Panel init OK");
}

void loop() {
  showColor("RED", 255, 0, 0);
  showColor("GREEN", 0, 255, 0);
  showColor("BLUE", 0, 0, 255);

  Serial.println("HELLO");
  panel->clearScreen();
  panel->setCursor(14, 12);
  panel->print("Hello!");
  delay(4000);
}
