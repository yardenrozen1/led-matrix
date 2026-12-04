"""Talks to the ESP32 board over UDP (protocol v2, must match clock.ino).

Frame packet:      'P' + uint16le first row + uint8 row count + RGB565le pixels
Brightness packet: 'B' + uint8 (0-255)
Config packet:     'C' + panel w, h, cols, rows (uint8) + lat, lon (float32le); the board answers 'A' + "ok" or a reason
"""
import array
import socket
import struct
import sys
import time

from PIL import Image

PORT = 4210            # must match clock.ino
MAX_PAYLOAD = 1400     # bytes of pixels per packet, stays under one WiFi frame
PACKET_GAP = 0.0015    # seconds between packets: sent all at once, the ESP32 dropped most of them
RETRY_LOOKUP = 30      # seconds between name lookups while the board is not found


def to_rgb565(picture):
    """The panel's colour format: 2 bytes per pixel, little-endian."""
    pixels = array.array("H", ((r >> 3) << 11 | (g >> 2) << 5 | b >> 3 for r, g, b in picture.convert("RGB").get_flattened_data()))
    if sys.byteorder != "little":
        pixels.byteswap()
    return pixels.tobytes()


def packets(img):
    """The frame cut into packets of whole rows."""
    data, width = to_rgb565(img), img.width
    rows = max(1, MAX_PAYLOAD // (width * 2))
    out = []
    for first in range(0, img.height, rows):
        count = min(rows, img.height - first)
        out.append(b"P" + first.to_bytes(2, "little") + bytes([count]) + data[first * width * 2:(first + count) * width * 2])
    return out


class Board:
    def __init__(self, host):
        self.host = host
        self.address = None
        self.ok = False
        self.next_lookup = 0.0
        self.quiet_until = 0.0  # frames pause until then, so a setup packet gets through
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def _resolve(self):
        """The board's IP, looked up again after a failure (at most every RETRY_LOOKUP s); None if not found."""
        if self.address is None and time.monotonic() >= self.next_lookup:
            try:
                self.address = socket.gethostbyname(self.host)
            except OSError:
                self.next_lookup = time.monotonic() + RETRY_LOOKUP
        return self.address

    def _send(self, packet):
        address = self._resolve()
        if address is None:
            self.ok = False
            return
        try:
            self.sock.sendto(packet, (address, PORT))
            self.ok = True
        except OSError:  # network gone: look the name up again next time
            self.ok, self.address = False, None
            self.next_lookup = time.monotonic() + RETRY_LOOKUP

    def send_frame(self, img):
        if time.monotonic() < self.quiet_until:
            return
        for packet in packets(img):
            self._send(packet)
            time.sleep(PACKET_GAP)

    def brightness(self, value):
        self._send(b"B" + bytes([max(0, min(255, int(value)))]))

    def configure(self, panels, lat, lon, tz="", timeout=1.0, tries=3):
        """Tells the board its panels and city. Returns "ok" or why not (the board's own reason, or no reply).
        Sent up to `tries` times: while frames stream in, the board's queue can drop this small packet."""
        address = self._resolve()
        if address is None:
            return "board not found"
        try:
            packet = config_packet(panels, lat, lon, tz)
        except (struct.error, KeyError, TypeError, ValueError, UnicodeEncodeError):
            return "bad setup"
        # a board flashed before the time zone was added drops any 'C' packet that is not exactly 13 bytes:
        # after the usual tries, ask once more without the time zone
        sends = [packet] * tries + ([packet[:13]] if len(packet) > 13 else [])
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:  # own socket, so the reply is not mixed with frames
            s.settimeout(timeout)
            for attempt, one in enumerate(sends):
                if attempt == 1:  # unanswered among the frames (a board set to another size missed it): pause them
                    self.quiet_until = time.monotonic() + len(sends) * timeout + 0.5
                    time.sleep(0.3)  # let the frames already on their way arrive first
                try:
                    s.sendto(one, (address, PORT))
                    reply, _ = s.recvfrom(64)
                    break
                except OSError:
                    continue
            else:  # board off or got a new address: look the name up again, and say so in the status
                self.ok, self.address, self.quiet_until = False, None, 0.0
                return "no reply"
        self.quiet_until = 0.0
        return reply[1:].decode("ascii", "replace") if reply[:1] == b"A" else "bad reply"


def config_packet(panels, lat, lon, tz=""):
    """'C' + panel width, height, columns, rows (1 byte each) + lat, lon (float32 little-endian),
    then, when given, the POSIX time zone as one length byte + ASCII (boards flashed before that ignore it: see configure)."""
    packet = b"C" + bytes([panels["panel_w"], panels["panel_h"], panels["cols"], panels["rows"]]) + struct.pack("<ff", lat, lon)
    if tz:
        packet += bytes([len(tz)]) + tz.encode("ascii")
    return packet


def self_check():
    img = Image.new("RGB", (128, 32), (255, 0, 0))
    ps = packets(img)
    assert all(len(p) <= 1404 for p in ps) and ps[0][:1] == b"P"
    assert sum(p[3] for p in ps) == 32 and ps[-1][1] + ps[-1][2] * 256 + ps[-1][3] == 32
    assert ps[0][4:6] == b"\x00\xf8"
    rows = 1400 // 128
    assert len(packets(Image.new("RGB", (64, 64)))) == 64 // rows + (1 if 64 % rows else 0)
    with_tz = config_packet({"panel_w": 64, "panel_h": 32, "cols": 2, "rows": 1}, 0, 0, "UTC0")
    assert len(with_tz) == 18 and with_tz[13] == 4 and with_tz.endswith(b"UTC0")
    c = config_packet({"panel_w": 64, "panel_h": 32, "cols": 2, "rows": 1}, 32.08, 34.78)
    assert len(c) == 13 and c.startswith(b"C\x40\x20\x02\x01")
    assert struct.unpack("<ff", c[5:]) == struct.unpack("<ff", struct.pack("<ff", 32.08, 34.78))
    import threading
    answers = []

    def answer_second_try():  # a board that misses the first packet (busy with frames) and answers the second
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as fake:
            fake.bind(("127.0.0.1", PORT))
            fake.settimeout(3)
            fake.recvfrom(64)
            _, sender = fake.recvfrom(64)
            fake.sendto(b"Aok", sender)

    helper = threading.Thread(target=answer_second_try)
    helper.start()
    time.sleep(0.1)
    answers.append(Board("127.0.0.1").configure({"panel_w": 64, "panel_h": 32, "cols": 2, "rows": 1}, 0, 0, timeout=0.3))
    helper.join()
    assert answers == ["ok"], answers
    def old_board():  # firmware from before the time zone: answers only a 13-byte packet
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as fake:
            fake.bind(("127.0.0.1", PORT))
            fake.settimeout(3)
            while True:
                data, sender = fake.recvfrom(64)
                if len(data) == 13:
                    return fake.sendto(b"Aok", sender)

    helper = threading.Thread(target=old_board)
    helper.start()
    time.sleep(0.1)
    old = Board("127.0.0.1").configure({"panel_w": 64, "panel_h": 32, "cols": 2, "rows": 1}, 0, 0, "UTC0", timeout=0.2, tries=2)
    helper.join()
    assert old == "ok", old
    quiet = Board("127.0.0.1")  # nothing answers there
    assert quiet.configure({"panel_w": 64, "panel_h": 32, "cols": 2, "rows": 1}, 0, 0, timeout=0.2) == "no reply"
    assert quiet.address is None and not quiet.ok  # looked up again next time, status honest
    assert quiet.configure({"panel_w": 64, "panel_h": 32, "cols": 2, "rows": 1}, float("nan"), 0, timeout=0.2) != "ok"
    # frames pause around a setup, so the small setup packet is not lost among them
    hushed = Board("127.0.0.1")
    sent = []
    hushed._send = sent.append
    hushed.quiet_until = time.monotonic() + 1
    hushed.send_frame(Image.new("RGB", (128, 32)))
    assert sent == []
    hushed.quiet_until = 0
    hushed.send_frame(Image.new("RGB", (128, 32)))
    assert sent
    assert Board("nowhere.invalid").configure({"panel_w": 64, "panel_h": 32, "cols": 2, "rows": 1}, 0, 0, timeout=0.2) == "board not found"
