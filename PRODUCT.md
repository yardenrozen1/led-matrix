# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
- The maker who owns the board (the author, at home, on a phone): checks what the board shows, switches modes, nudges brightness, rearranges widgets. Daily, quick, one hand.
- Other makers who find the project on GitHub, build the same hardware and run the same site. The site doubles as the project's showcase (README screenshots) and must convince them to build it. Both audiences weigh equally.

## Product Purpose
A self-hosted controller for a DIY HUB75 LED matrix: a "brain" on a home computer draws every frame and sends it to an ESP32-S3 over WiFi; the phone site decides what the panels show. Success: the board shows the right thing without fiddling, and a visitor understands the project from the site at a glance.

## Positioning
A smart room display that is a clock, weather, stocks and date screen most of the time, and on its own becomes a now-playing screen (album cover, title, artist, synced lyrics) when it hears a song in the room, via Shazam recognition from a microphone. The combination, plus a no-code canvas editor for any panel count and size, is the point.

## Operating Context
- Phone browser on the home WiFi, opened by IP/QR; no app store, no accounts.
- The board sits in a room; the brain runs 24/7 on an old laptop near the music.
- Real hardware: two 64x32 panels (128x32) today; any count of same-size panels supported.

## Capabilities and Constraints
- Modes: normal, music (auto on recognized song), scheduled (hours/days, may cross midnight), extra/manual. Music and manual-mode interplay is a user setting (requested 2026-12-03).
- Widgets: clock, date, weather, stock, cover, title, artist, lyrics; drag/resize on a pixel canvas; colour per widget.
- Live preview is the exact frame sent to the board.
- Brightness per mode; must be settable to an exact value (slider alone was rejected).
- Recognition limited by the microphone and by Shazam rate limits; UI must not promise instant recognition.
- Stack: Python (FastAPI) brain serving vanilla HTML/CSS/JS, no build step. Firmware: Arduino ESP32-S3.
- No auth on the site (home network only) - known shortcut before publishing.

## Brand Commitments
- Language: English by default, Hebrew switch (RTL) remembered per browser.
- The user rejected three directions as "looks AI": dark control-room dashboard, colourful glassmorphism gradient, retro neon terminal.
- Product rule from the user: when two behaviours are both reasonable, offer a setting to switch, with a default.

## Evidence on Hand
- Real board renders from the brain (`/api/preview.png`, `led_preview` LED-dot rendering).
- Real songs recognized in testing (e.g. Olivia Rodrigo, Sabrina Carpenter, Taylor Swift) - for screenshots only with real data.
- No users, stars, testimonials or benchmarks yet: do not fabricate any.

## Product Principles
- The board is the hero: the site serves the physical screen, never competes with it.
- Glanceable first, editable second: status and quick controls before configuration.
- Every behaviour the user might want either way is a setting, with a sane default.
- Nothing requires editing code to set up or change.

## Accessibility & Inclusion
- Full RTL support for Hebrew; tap targets usable one-handed on a phone; text legible on small screens.
