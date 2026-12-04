"""Shows lyric font options on the panels, one after another, each with its number on the left panel.

Run:  .venv\\Scripts\\python font_test.py ledmatrix.local
"""
import socket
import sys
import time

from PIL import Image

import now_playing as np
from pixelfont import PixelFont

OPTIONS = [  # (number, file, tight spacing)
    (1, "6x10", True),
    (2, "6x10", False),
    (3, "6x12", False),
    (4, "6x13", False),
    (5, "5x8", False),
]
SAMPLE = {"lyrics": [(0, "כמו פרח שאסור היה לקטוף Put a gun against his head")], "artist": "", "title": "", "cover": None}
LABEL = PixelFont(np.HERE / "fonts" / "6x13.bdf")

if __name__ == "__main__":
    address = socket.gethostbyname(sys.argv[1] if len(sys.argv) > 1 else "ledmatrix.local")
    for _ in range(3):
        for number, name, tight in OPTIONS:
            np.LYRIC_FONT = PixelFont(np.HERE / "fonts" / f"{name}.bdf", tight=tight)
            print(number, name, "tight" if tight else "")
            began = time.monotonic()
            while time.monotonic() - began < 6:
                picture = Image.new("RGB", (np.WIDTH, np.HEIGHT))
                LABEL.draw(picture, (26, 9), str(number), (255, 255, 255))
                picture.paste(np.lyrics_panel(SAMPLE, time.monotonic() - began + 0.5), (64, 0))
                np.send_frame(picture, address)
                time.sleep(0.1)
