#include <ESP32-HUB75-MatrixPanel-I2S-DMA.h>
#include <ESP32-VirtualMatrixPanel-I2S-DMA.h>
#include <ESPmDNS.h>
#include <HTTPClient.h>
#include <Preferences.h>
#include <WiFi.h>
#include <WiFiMulti.h>
#include <WiFiUdp.h>
#include <driver/gpio.h>
#include <esp_heap_caps.h>
#include <esp_task_wdt.h>
#include <time.h>
#if !__has_include("config.h")
#error "Copy clock/config.example.h to clock/config.h and set your pins (see the README)"
#endif
#if !__has_include("secrets.h")
#error "Copy clock/secrets.example.h to clock/secrets.h and fill in your WiFi (see the README)"
#endif
#include "config.h"
#include "secrets.h"

HUB75_I2S_CFG::i2s_pins pins = PINS;  // from config.h
const int usedPins[] = USED_PINS;

// The panels and city, set from the site and kept in flash (Preferences namespace "panel")
struct BoardConfig {
  uint8_t panelW, panelH, cols, rows;
  float lat, lon;
};
const BoardConfig DEFAULT_CONFIG = {64, 32, 2, 1, 0.0f, 0.0f};  // two 64x32 panels in a row; the brain sends the real setup
BoardConfig cfg = DEFAULT_CONFIG;
Preferences prefs;

MatrixPanel_I2S_DMA *panel;
WiFiMulti wifiNetworks;  // the networks from secrets.h; joins the strongest
VirtualMatrixPanel *grid = nullptr;  // only when the panels are in more than one row
Adafruit_GFX *screen;                // what we draw on: the panel chain, or the grid over it
char shown[24] = "";  // what is on screen now, so we redraw only on change
volatile int wifiReason = 0;  // why the last WiFi attempt failed, 0 = no failure yet

volatile bool wifiDropped = false;  // set on every disconnect: the UDP socket must be opened again after it

void onWiFiFail(WiFiEvent_t event, WiFiEventInfo_t info) {
  wifiReason = info.wifi_sta_disconnected.reason;
  wifiDropped = true;
}

// At most 10 letters, so it fits the small line
const char *wifiStatus() {
  switch (wifiReason) {
    case 0: return "connecting";
    case WIFI_REASON_NO_AP_FOUND: return "not found";
    case WIFI_REASON_AUTH_EXPIRE:
    case WIFI_REASON_AUTH_FAIL:
    case WIFI_REASON_4WAY_HANDSHAKE_TIMEOUT:
    case WIFI_REASON_HANDSHAKE_TIMEOUT: return "password?";
    default: {
      static char other[11];
      snprintf(other, sizeof(other), "error %d", wifiReason);
      return other;
    }
  }
}

bool validPanels(int w, int h, int cols, int rows) {
  bool size = (w == 16 || w == 32 || w == 64 || w == 128) && (h == 16 || h == 32 || h == 64 || h == 128);
  return size && cols >= 1 && rows >= 1 && cols * rows <= 16;
}

BoardConfig readConfig(const char *prefix) {
  char key[12];
  BoardConfig c = DEFAULT_CONFIG;
  snprintf(key, sizeof(key), "%sw", prefix);    c.panelW = prefs.getUChar(key, c.panelW);
  snprintf(key, sizeof(key), "%sh", prefix);    c.panelH = prefs.getUChar(key, c.panelH);
  snprintf(key, sizeof(key), "%scols", prefix); c.cols = prefs.getUChar(key, c.cols);
  snprintf(key, sizeof(key), "%srows", prefix); c.rows = prefs.getUChar(key, c.rows);
  snprintf(key, sizeof(key), "%slat", prefix);  c.lat = prefs.getFloat(key, c.lat);
  snprintf(key, sizeof(key), "%slon", prefix);  c.lon = prefs.getFloat(key, c.lon);
  return validPanels(c.panelW, c.panelH, c.cols, c.rows) ? c : DEFAULT_CONFIG;
}

void writeConfig(const char *prefix, const BoardConfig &c) {
  char key[12];
  snprintf(key, sizeof(key), "%sw", prefix);    prefs.putUChar(key, c.panelW);
  snprintf(key, sizeof(key), "%sh", prefix);    prefs.putUChar(key, c.panelH);
  snprintf(key, sizeof(key), "%scols", prefix); prefs.putUChar(key, c.cols);
  snprintf(key, sizeof(key), "%srows", prefix); prefs.putUChar(key, c.rows);
  snprintf(key, sizeof(key), "%slat", prefix);  prefs.putFloat(key, c.lat);
  snprintf(key, sizeof(key), "%slon", prefix);  prefs.putFloat(key, c.lon);
}

// Weather for the configured city from open-meteo.com (free for private use, no key)
// shortcut: plain HTTP, switch to HTTPS if anything private is ever sent
const uint32_t MINUTE = 60000;
float temperature = NAN;      // NAN = not known
uint32_t temperatureAt = 0;   // when it was received
uint32_t nextWeather = 0;     // when to ask again

// Finds the temperature in the reply, NAN if it is missing or makes no sense
float parseTemperature(const String &reply) {
  int start = reply.indexOf("\"current\":");  // skips "current_units", which has the same field name
  if (start < 0) return NAN;
  const char *key = "\"temperature_2m\":";
  int at = reply.indexOf(key, start);
  if (at < 0) return NAN;
  const char *from = reply.c_str() + at + strlen(key);
  char *end;
  float value = strtof(from, &end);
  return (end == from || !(value > -60 && value < 60)) ? NAN : value;
}

void updateWeather() {
  if (!isnan(temperature) && millis() - temperatureAt > 60 * MINUTE) temperature = NAN;  // too old to show
  if (WiFi.status() != WL_CONNECTED || (int32_t)(millis() - nextWeather) < 0) return;
  if (cfg.lat == 0 && cfg.lon == 0) return;  // no city picked yet: no weather rather than the weather at sea off Africa
  nextWeather = millis() + MINUTE;  // retry in a minute if this fails
  char url[160];
  snprintf(url, sizeof(url), "http://api.open-meteo.com/v1/forecast?latitude=%.2f&longitude=%.2f&current=temperature_2m", cfg.lat, cfg.lon);
  HTTPClient http;
  http.setConnectTimeout(4000);
  http.setTimeout(4000);
  if (!http.begin(url)) return;
  int code = http.GET();
  float value = code == HTTP_CODE_OK ? parseTemperature(http.getString()) : NAN;
  http.end();
  Serial.printf("Weather: code %d, %.1f\n", code, value);
  if (isnan(value)) return;
  temperature = value;
  temperatureAt = millis();
  nextWeather = millis() + 15 * MINUTE;
}

void checkParser() {
  bool ok = fabsf(parseTemperature("{\"current_units\":{\"temperature_2m\":\"C\"},\"current\":{\"interval\":900,\"temperature_2m\":16.6}}") - 16.6f) < 0.01f
    && parseTemperature("{\"current\":{\"temperature_2m\":-3.2}}") < -3
    && isnan(parseTemperature("{\"current\":{\"temperature_2m\":null}}"))
    && isnan(parseTemperature("error"));
  Serial.println(ok ? "Parser check OK" : "Parser check FAILED");
}

// Protocol v2 (must match brain/board.py), UDP port 4210:
//   'P' + uint16le first row + uint8 row count + RGB565le pixels of those whole rows
//   'B' + uint8 brightness
//   'C' + panel w, h, cols, rows (uint8) + lat, lon (float32le)  -> answers 'A' + "ok" or a reason
const int FRAME_PORT = 4210;
WiFiUDP udp;
int boardW = 128, boardH = 32;  // whole board in pixels, from cfg
uint16_t *picture = nullptr;    // the picture being received, put together row by row (in PSRAM)
int nextRow = 0;                // the row the next packet should start at
bool whole = false;             // no rows lost since the picture started
bool remote = false;        // true while the laptop is sending pictures
uint32_t lastFrameAt = 0;
uint32_t frames = 0, packets = 0, skipped = 0, drawMax = 0, flipMax = 0, statsAt = 0;  // counted for the serial monitor
uint32_t restartAt = 0;     // when a new panel setup was accepted: restart shortly to use it

void reply(const char *text) {
  udp.beginPacket(udp.remoteIP(), udp.remotePort());
  udp.write('A');
  udp.write((const uint8_t *)text, strlen(text));
  udp.endPacket();
}

// Bytes of internal memory the panel library takes (its rowBitStruct buffers): half the panel height
// x the whole chain's width x 8 colour bits x 2 bytes, twice for the double buffer
size_t panelMemory(const BoardConfig &c) {
  return (size_t)(c.panelH / 2) * c.panelW * c.cols * c.rows * 8 * 2 * 2;
}

// The board clock's time zone (POSIX TZ string), set from the site; config.h's DEFAULT_TZ until then
void applyTimeZone(const String &tz) {
  configTzTime(tz.c_str(), "pool.ntp.org");
}

void receiveConfig(int size) {
  uint8_t data[12];
  if (udp.read(data, sizeof(data)) != sizeof(data)) return reply("short packet");
  if (size > 13) {  // newer brains add the time zone: length byte + ASCII; older ones send only 13 bytes
    int len = udp.read();
    char tz[48];
    if (len < 1 || len > 47 || size != 14 + len || udp.read((uint8_t *)tz, len) != len) return reply("bad time zone");
    tz[len] = 0;
    if (prefs.getString("tz", DEFAULT_TZ) != tz) {
      prefs.putString("tz", tz);
      applyTimeZone(tz);
      shown[0] = 0;  // redraw the clock in the new time
    }
  }
  BoardConfig next = {data[0], data[1], data[2], data[3], 0, 0};
  memcpy(&next.lat, data + 4, 4);
  memcpy(&next.lon, data + 8, 4);
  if (!validPanels(next.panelW, next.panelH, next.cols, next.rows)) return reply("bad panel size");
  if (!(next.lat > -90 && next.lat < 90 && next.lon > -180 && next.lon < 180)) return reply("bad city");
  size_t need = (size_t)next.panelW * next.cols * next.panelH * next.rows * 2;
  if (need > heap_caps_get_free_size(MALLOC_CAP_SPIRAM) / 2) return reply("not enough memory");
  // The panel library's buffers live in internal DMA memory: the current ones are freed at restart, plus 25% spare
  size_t room = heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_DMA) + panelMemory(cfg);
  if (panelMemory(next) + panelMemory(next) / 4 > room) return reply("not enough memory");
  bool samePanels = next.panelW == cfg.panelW && next.panelH == cfg.panelH && next.cols == cfg.cols && next.rows == cfg.rows;
  if (samePanels) {  // only the city changed (or nothing): no restart needed
    cfg.lat = next.lat;
    cfg.lon = next.lon;
    writeConfig("", cfg);
    nextWeather = 0;
    return reply("ok");
  }
  writeConfig("prev", cfg);  // to go back to if the new panels fail to start
  writeConfig("", next);
  prefs.putUChar("state", 1);  // 1 = new setup to try at the next start
  Serial.printf("New panels %dx%d, %d cols x %d rows: restarting\n", next.panelW, next.panelH, next.cols, next.rows);
  reply("ok");
  restartAt = millis() + 200;
}

const uint32_t QUIET_RESTART = 30000;  // no packet at all for this long: open the socket again

void receiveFrames() {
  static bool listening = false;
  static uint32_t lastPacketAt = 0;
  // The board once kept running but heard nothing until reset: the socket died, likely after a WiFi drop.
  // The brain sends something at least every minute, so a long silence also means: start listening again.
  if (listening && (wifiDropped || millis() - lastPacketAt > QUIET_RESTART)) {
    Serial.println(wifiDropped ? "WiFi dropped: listening again" : "No packets for 30 s: listening again");
    udp.stop();
    MDNS.end();
    listening = false;
    wifiDropped = false;
  }
  if (!listening && WiFi.status() == WL_CONNECTED) {
    wifiDropped = false;
    listening = udp.begin(FRAME_PORT);
    MDNS.begin("ledmatrix");  // the laptop finds us as ledmatrix.local
    lastPacketAt = millis();
    Serial.printf("Listening on %s:%d\n", WiFi.localIP().toString().c_str(), FRAME_PORT);
  }
  if (!listening) return;
  int size;
  while ((size = udp.parsePacket()) > 0) {
    lastPacketAt = millis();
    uint8_t head[4];
    if (udp.read(head, 1) != 1) continue;
    if (head[0] == 'B' && size == 2) {
      panel->setBrightness8(udp.read());
      continue;
    }
    if (head[0] == 'C' && size >= 13) {
      receiveConfig(size);
      continue;
    }
    if (head[0] != 'P' || size < 4 || udp.read(head + 1, 3) != 3) continue;
    int first = head[1] | head[2] << 8, count = head[3];
    if (count == 0 || first + count > boardH || size != 4 + count * boardW * 2) continue;  // wrong size: not for this board
    // only copy into memory here (fast), so the next packet is picked up quickly
    if (udp.read((uint8_t *)(picture + first * boardW), count * boardW * 2) != count * boardW * 2) continue;
    packets++;
    if (first == 0) whole = true;      // a new picture starts
    else if (first != nextRow) whole = false;  // rows in between were lost
    nextRow = first + count;
    remote = true;
    lastFrameAt = millis();
    if (nextRow != boardH) continue;
    if (!whole) {  // rows were lost: skip this picture rather than show it half old
      skipped++;
      continue;
    }
    uint32_t t0 = micros();
    screen->drawRGBBitmap(0, 0, picture, boardW, boardH);  // drawn in the hidden buffer
    uint32_t t1 = micros();
    panel->flipDMABuffer();  // show the whole picture at once
    uint32_t t2 = micros();
    drawMax = max(drawMax, t1 - t0);
    flipMax = max(flipMax, t2 - t1);
    frames++;
  }
  if (remote && millis() - statsAt >= 1000) {  // how many pictures really arrive, to spot lost packets
    Serial.printf("frames/s %u, skipped %u, packets/s %u, slowest draw %u us, slowest flip %u us\n", frames, skipped, packets, drawMax, flipMax);
    frames = packets = skipped = drawMax = flipMax = 0;
    statsAt = millis();
  }
  if (remote && millis() - lastFrameAt > 5000) {  // laptop stopped: back to the clock
    remote = false;
    shown[0] = 0;  // forces the clock to redraw
  }
}

// Shows a big line and a small line under it, centred on the whole board
void show(const char *big, const char *small) {
  char next[24];
  snprintf(next, sizeof(next), "%s|%s", big, small);
  if (strcmp(next, shown) == 0) return;
  strcpy(shown, next);
  Serial.println(shown);
  int size = (boardW >= 64 && boardH >= 24) ? 2 : 1;  // built-in font: 6x8 pixels per letter at size 1
  int top = (boardH - (8 * size + 2 + 8)) / 2;
  panel->clearScreen();
  screen->setTextSize(size);
  screen->setTextColor(panel->color565(255, 255, 255));
  screen->setCursor((boardW - (int)strlen(big) * 6 * size) / 2, max(top, 0));
  screen->print(big);
  screen->setTextSize(1);
  screen->setTextColor(panel->color565(0, 160, 255));
  screen->setCursor(max((boardW - (int)strlen(small) * 6) / 2, 0), max(top, 0) + 8 * size + 2);
  screen->print(small);
  panel->flipDMABuffer();  // show what was just drawn
}

// Starts the panels with cfg; false if they do not fit in memory
bool startPanels() {
  HUB75_I2S_CFG config(cfg.panelW, cfg.panelH, cfg.cols * cfg.rows, pins);
  config.double_buff = true;  // draw in a hidden copy and swap, so a half-drawn picture is never seen
  panel = new MatrixPanel_I2S_DMA(config);
  boardW = cfg.panelW * cfg.cols;
  boardH = cfg.panelH * cfg.rows;
  picture = (uint16_t *)heap_caps_malloc(boardW * boardH * 2, MALLOC_CAP_SPIRAM);
  if (!picture || !panel->begin()) return false;
  if (cfg.rows > 1) {
    // shortcut: chain order untested (only 2 panels in one row exist); change the chain type if rows come out swapped
    grid = new VirtualMatrixPanel(*panel, cfg.rows, cfg.cols, cfg.panelW, cfg.panelH, CHAIN_TOP_RIGHT_DOWN);
    screen = grid;
  } else {
    screen = panel;
  }
  return true;
}

const char *resetName(esp_reset_reason_t r) {
  switch (r) {
    case ESP_RST_POWERON: return "power on";
    case ESP_RST_SW: return "restart (new panels?)";
    case ESP_RST_PANIC: return "crash";
    case ESP_RST_INT_WDT:
    case ESP_RST_TASK_WDT:
    case ESP_RST_WDT: return "WATCHDOG: the program was stuck";
    case ESP_RST_BROWNOUT: return "power too weak";
    default: return "other";
  }
}

void setup() {
  Serial.begin(115200);
  esp_reset_reason_t why = esp_reset_reason();
  Serial.printf("Started, reason: %s (%d)\n", resetName(why), (int)why);
  checkParser();

  prefs.begin("panel", false);
  uint8_t state = prefs.getUChar("state", 0);
  if (state == 2) {  // the last try of new panels never finished starting: go back
    Serial.println("New panels did not start last time: going back to the previous setup");
    writeConfig("", readConfig("prev"));
    prefs.putUChar("state", 0);
    state = 0;
  }
  cfg = readConfig("");
  if (state == 1) prefs.putUChar("state", 2);  // trying new panels now
  Serial.printf("Panels %dx%d, %d cols x %d rows\n", cfg.panelW, cfg.panelH, cfg.cols, cfg.rows);

  if (!startPanels()) {
    Serial.println("Panel init FAILED");
    if (state == 1) {  // the new panels do not fit: go back and start again
      writeConfig("", readConfig("prev"));
      prefs.putUChar("state", 0);
      ESP.restart();
    }
    while (true) delay(1000);
  }
  if (state == 1) prefs.putUChar("state", 0);  // the new panels work
  // Lower drive strength is cleaner on long jumper wires (config.h); the library default garbled text here
  for (int pin : usedPins) gpio_set_drive_capability((gpio_num_t)pin, (gpio_drive_cap_t)DRIVE_STRENGTH);
  panel->setBrightness8(60);  // low brightness (0-255) keeps the current low
  screen->setTextWrap(false);

  WiFi.mode(WIFI_STA);
  WiFi.onEvent(onWiFiFail, ARDUINO_EVENT_WIFI_STA_DISCONNECTED);
  WiFi.setSleep(false);  // WiFi power saving delayed pictures by up to 150 ms, making animations stutter
  // Several networks: secrets.h may add WIFI_NAME_2 / WIFI_PASSWORD_2 and WIFI_NAME_3 / WIFI_PASSWORD_3
  wifiNetworks.addAP(WIFI_NAME, WIFI_PASSWORD);
#ifdef WIFI_NAME_2
  wifiNetworks.addAP(WIFI_NAME_2, WIFI_PASSWORD_2);
#endif
#ifdef WIFI_NAME_3
  wifiNetworks.addAP(WIFI_NAME_3, WIFI_PASSWORD_3);
#endif
  wifiNetworks.run();  // joins the strongest one it can see; loop() tries again while disconnected
  applyTimeZone(prefs.getString("tz", DEFAULT_TZ));

  // Watchdog: if loop() is stuck for 15 s (it once froze for good), the board restarts by itself.
  // 15 s, not less: a weather request may take up to 8 s.
  esp_task_wdt_config_t watchdog = {.timeout_ms = 15000, .idle_core_mask = 0, .trigger_panic = true};
  esp_task_wdt_reconfigure(&watchdog);
  enableLoopWDT();
}

void loop() {
  static uint32_t wifiTriedAt = 0;
  if (WiFi.status() != WL_CONNECTED && millis() - wifiTriedAt > 10000) {  // dropped: try all networks again
    wifiTriedAt = millis();
    wifiNetworks.run();
  }
  if (restartAt && (int32_t)(millis() - restartAt) >= 0) ESP.restart();
  receiveFrames();
  if (remote) {
    yield();  // no waiting: packets must be picked up as soon as they arrive
    return;
  }
  updateWeather();
  struct tm t;
  if (getLocalTime(&t, 0)) {
    char hour[6], date[11];
    strftime(hour, sizeof(hour), "%H:%M", &t);
    if (isnan(temperature)) {
      strftime(date, sizeof(date), "%d/%m/%Y", &t);
    } else {
      snprintf(date, sizeof(date), "%02d/%02d %dC", t.tm_mday, t.tm_mon + 1, (int)lroundf(temperature));
    }
    show(hour, date);
  } else if (WiFi.status() != WL_CONNECTED) {
    show("WiFi", wifiStatus());
  } else {
    show("Time", "waiting...");
  }
  delay(20);  // short, so pictures from the laptop are picked up quickly
}
