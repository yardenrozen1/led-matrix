// Board settings for your wiring. Copy this file to config.h and edit it; config.h is not shared with git.

// HUB75 connector -> ESP32-S3 GPIO, in this order:
//   R1, G1, B1, R2, G2, B2, A, B, C, D, E (-1 when your panel has no E pin, e.g. 32-row panels), LAT, OE, CLK
#define PINS {4, 5, 6, 7, 15, 16, 18, 8, 9, 10, -1, 13, 17, 12}

// The same pins without the unused ones (-1); their drive strength is set below
#define USED_PINS {4, 5, 6, 7, 15, 16, 18, 8, 9, 10, 13, 17, 12}

// GPIO drive strength 0 (weakest) to 3 (library default). With long jumper wires, 0 often removes
// garbled pixels and flicker; use a higher value with short, direct ribbon cables.
#define DRIVE_STRENGTH 0

// The board's own backup clock uses this time zone until you pick one on the site (Setup > Time zone).
// POSIX format, e.g. "UTC0", "GMT0BST,M3.5.0/1,M10.5.0", "IST-2IDT,M3.4.4/26,M10.5.0".
#define DEFAULT_TZ "UTC0"
