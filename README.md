# LED Matrix

**English** · [עברית](README.he.md)

An LED board that knows what song is playing. Most of the time it shows the clock, date, weather and stocks. When music plays in the room, it recognises the song and shows the album cover, title, artist and lyrics in time with the music.

You lay out every screen from a website on your phone.

<p>
  <img src="docs/images/preview-normal.png" alt="The board showing 21:30, 04/12 and 12°C (rendered preview)" width="49%">
  <img src="docs/images/preview-music.png" alt="The board showing an album cover, song title, artist and lyrics (rendered preview)" width="49%">
</p>
<sub>Rendered previews of the two default modes, drawn by the same code that feeds the panels.</sub>

## How it works

- **The brain:** a computer with a microphone (Windows is tested). It listens to the room, recognises songs through Shazam, draws every frame and sends it to the board over WiFi. It also serves the website.
- **The board:** an ESP32-S3 that shows the frames it receives. When the brain is off, it keeps a clock of its own.

## Features

- **Modes:** Normal, Music (turns on by itself when a song is recognised), scheduled modes (e.g. night, by time and day), and modes you pick by hand.
  - Priority: picked by hand, then Music, then scheduled, then Normal.
  - Per mode, you choose whether a new song interrupts it, and what comes back when the song ends.
- **Widgets:** clock, date, weather, stock, album cover, song title, artist, lyrics. Drag and resize them on the live preview; each one has its own colour.
- **Panels:** any number of same-sized HUB75 panels (16 to 128 pixels a side). Changing the size refits every layout, and the change can be undone.
- **Party mode:** the board follows the beat it hears in the room. A light-show widget (spectrum, wave, pulse, sparkles, fire, rainbow) with cover, rainbow or your own colours, and per-mode party effects (flash on the beat, colour change, breathing, text colours on the beat). Two ready-made party modes; flashing is never faster than 3 a second and can be turned down from the Board screen.
- **Lyrics:** light up as they are sung (like Apple Music), karaoke in two colours, or plain; title, artist and lyrics can take their colours from the album cover.
- **Site:** English and Hebrew, light and dark, works on a phone. Optional PIN.

<p>
  <img src="docs/images/board-light.png" alt="The Board screen of the site, light" width="32%">
  <img src="docs/images/editor-dark.png" alt="The Editor screen of the site, dark" width="32%">
  <img src="docs/images/setup-light.png" alt="The Setup screen of the site, light" width="32%">
</p>

## Hardware

- An ESP32-S3 board with PSRAM. Tested: YD-ESP32-S3 N16R8 (16 MB flash, 8 MB PSRAM).
- HUB75 panels, all the same size, chained: from the ESP32 to the first panel's IN, from its OUT to the next panel's IN. Tested: two 64×32 panels side by side.
- A **5 V** power supply for the panels (never 6 V). 5 V 3 A is enough for two panels at low brightness; for full brightness use 5 V 8–10 A. Turn on the panel power first, then USB.
- A computer for the brain, with a microphone, on the same WiFi as the board.

### Wiring (panel pin → ESP32 GPIO)

| R1 | G1 | B1 | R2 | G2 | B2 | A | B | C | D | LAT | OE | CLK |
|----|----|----|----|----|----|---|---|---|---|-----|----|-----|
| 4 | 5 | 6 | 7 | 15 | 16 | 18 | 8 | 9 | 10 | 13 | 17 | 12 |

E is not used on 32-row panels. Your pins go in `clock/config.h` (next step), so any wiring works.

## Flash the board

1. Install the [Arduino IDE](https://www.arduino.cc/en/software), then in it:
   - the **esp32** board core by Espressif, version 3.3.x (Boards Manager);
   - the libraries **ESP32 HUB75 LED MATRIX PANEL DMA Display**, **Adafruit GFX Library** and **Adafruit BusIO** (Library Manager).
2. In the `clock` folder, copy the two example files and edit the copies:
   - `config.example.h` → `config.h`: your pins, the pin drive strength, and the time zone the board starts with.
   - `secrets.example.h` → `secrets.h`: your WiFi name and password (up to three networks).

   Both copies stay on your computer; git ignores them.
3. Open `clock/clock.ino` and choose these board options:
   - Board: **ESP32S3 Dev Module**
   - Flash Size: **16MB**
   - PSRAM: **OPI PSRAM**
   - Partition Scheme: **16M Flash (3MB APP/9.9MB FATFS)**
4. Upload. The board joins your WiFi and calls itself `ledmatrix.local` on the network.

**Garbled pixels or flicker?** Lower `DRIVE_STRENGTH` in `config.h` (0 is the weakest). With long jumper wires, 0 usually fixes it.

## Run the brain

### Windows (tested)

1. Install [Python](https://www.python.org/downloads/) 3.13 or newer.
2. Copy the whole project folder to the computer, open PowerShell in it and run:
   ```powershell
   powershell -ExecutionPolicy Bypass -File setup.ps1
   ```
   It installs the libraries, tests the microphone with Shazam, and asks before each change to Windows: starting the brain at sign-in, not sleeping on mains power, and opening the site to phones on your home network.
3. The brain writes its log to `brain\brain.log`.

To run it by hand instead:

```powershell
cd brain
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python brain.py ledmatrix.local
```

### macOS and Linux (untested)

```sh
cd brain
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python brain.py ledmatrix.local
```

The microphone library (`sounddevice`) needs PortAudio: `brew install portaudio` on macOS, `sudo apt install libportaudio2` on Debian/Ubuntu.

Only one brain may run at a time.

## Use the site

The brain prints `site: http://<address>:8080`. Open it on a phone on the same WiFi. The Setup screen also shows a QR code for other phones.

- **Board:** what the panels show now, what is playing, the mode, brightness, and whether songs interrupt.
- **Editor:** each mode's layout. Add widgets, drag them, drag a corner to resize; set the mode's name, brightness and schedule.
- **Setup:** panels, city (search by name, for the weather), time zone (for the board's own clock), language, appearance, and Advanced.

### PIN

By default anyone on your WiFi can change the board. To require a PIN, open **Setup → Advanced → PIN**. Each phone asks for it once and remembers it.

**Forgot the PIN?** Stop the brain, delete the `"pin_hash"` line from `brain/settings.json`, and start it again.

## Troubleshooting

- **The site says "board not found":** the brain cannot find `ledmatrix.local`. Check that the board and the computer are on the same WiFi. Some routers block `.local` names; then run the brain with the board's IP address instead (`brain.py 192.168.x.y`).
- **The board shows a clock but not the brain's picture:** the brain is not running, or a firewall blocks UDP port 4210 out of the computer.
- **Songs are not recognised:** check the microphone in your system settings, and see `brain/brain.log`. Set `LISTEN_LOG=1` before starting the brain to log every listen.
- **Phones cannot open the site:** allow TCP port 8080 in the computer's firewall (`setup.ps1` offers to do this on Windows).
- **Checks:** `.venv\Scripts\python check_all.py` in the `brain` folder runs every module's self-test.

## Privacy

- To recognise a song, the brain sends the last 12 seconds of the room's sound to Shazam, only when it hears something; while a song plays it asks rarely (about every 45 seconds, more often near the song's end). The sound is kept in memory for those seconds and never saved.
- Song recognition uses [shazamio](https://github.com/shazamio/ShazamIO), an unofficial library; it may stop working if Shazam changes.
- **Optional backup: [AudD](https://audd.io/)**, a paid service with some free requests. Put your key in `brain/audd_key.txt` (git ignores it) and choose in **Setup → Advanced → Song recognition**: AudD only when Shazam is busy (the default), Shazam only, or AudD only. Without a key, only Shazam is used.
- Weather and city search come from [Open-Meteo](https://open-meteo.com/), album covers from [Deezer](https://www.deezer.com/), lyrics from [LRCLIB](https://lrclib.net/), and stock prices from an unofficial Yahoo Finance endpoint. Only the city's coordinates, the song's name or the stock symbol are sent.
- The site has no accounts and no tracking. Settings stay in `brain/settings.json` on your computer.

## Known limits

- WiFi is set in `secrets.h`; there is no way yet to set it from the phone.
- Panels in more than one row are untested.

## Licence

[MIT](LICENSE). The fonts in `brain/web/fonts` are under the SIL Open Font License (see the `OFL-*.txt` files there).
