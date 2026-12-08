"""Reads a BDF pixel font (e.g. fonts/6x10.bdf) and draws text with it, any Unicode letter included.
Pillow's own BDF support keeps only 256 characters, which leaves out Hebrew."""
from PIL import Image, ImageDraw, ImageFont


class PixelFont:
    def __init__(self, path, tight=False):
        """tight=True: each letter takes only its own width plus 1 pixel, instead of a fixed cell."""
        self.glyphs = {}  # character -> (advance, width, height, x offset, y offset, rows of bits)
        self.ascent = 0
        glyph = None
        for line in open(path, encoding="latin-1"):
            key, _, rest = line.strip().partition(" ")
            if key == "FONT_ASCENT":
                self.ascent = int(rest)
            elif key == "ENCODING":
                glyph = {"code": int(rest.split()[0]), "rows": []}
            elif key == "DWIDTH" and glyph:
                glyph["advance"] = int(rest.split()[0])
            elif key == "BBX" and glyph:
                glyph["box"] = [int(n) for n in rest.split()]
            elif key == "BITMAP" and glyph:
                glyph["bits"] = True
            elif key == "ENDCHAR" and glyph:
                if glyph["code"] >= 0:
                    w, h, dx, dy = glyph["box"]
                    rows = [int(r, 16) << (32 - len(r) * 4) for r in glyph["rows"]]  # left-align every row
                    self.glyphs[chr(glyph["code"])] = (glyph["advance"], w, h, dx, dy, rows)
                glyph = None
            elif glyph and glyph.get("bits"):
                glyph["rows"].append(key)
        self.height = max(g[2] for g in self.glyphs.values())
        if tight:
            for char, (advance, w, h, dx, dy, rows) in self.glyphs.items():
                lit = [col for col in range(w) if any(bits >> (31 - col) & 1 for bits in rows)]
                if lit:  # move the first lit column to the start, then 1 pixel gap after the last one
                    self.glyphs[char] = (lit[-1] - lit[0] + 2, w, h, -lit[0], dy, rows)
                else:  # space and other empty characters
                    self.glyphs[char] = (max(advance // 2, 2), w, h, dx, dy, rows)

    def glyph(self, char):
        return self.glyphs.get(char) or self.glyphs.get("?")

    def textlength(self, text):
        return sum(self.glyph(c)[0] for c in text)

    def draw(self, image, xy, text, color):
        """Draws text with its top-left corner at xy. Pixels outside the image are skipped."""
        x, top = xy
        for char in text:
            advance, w, h, dx, dy, rows = self.glyph(char)
            y0 = top + self.ascent - h - dy
            for row, bits in enumerate(rows):
                for col in range(w):
                    if bits >> (31 - col) & 1:
                        px, py = x + dx + col, y0 + row
                        if 0 <= px < image.width and 0 <= py < image.height:
                            image.putpixel((px, py), color)
            x += advance


class TrueTypeFont:
    """A computer font (e.g. C:/Windows/Fonts/arial.ttf) drawn pixel-sharp, with PixelFont's methods.
    height is the ink from the tallest letter to the lowest tail, so rows sit as tight as PixelFont's."""
    SAMPLE = "Hbdfghjklpqy0123456789לךןףץק"  # no accents or "|": they would push every row apart

    def __init__(self, path, size):
        self.font = ImageFont.truetype(str(path), size)
        _, self.top, _, bottom = self.font.getbbox(self.SAMPLE)
        self.height = bottom - self.top

    def textlength(self, text):
        return round(self.font.getlength(text))

    def draw(self, image, xy, text, color):
        drawing = ImageDraw.Draw(image)
        drawing.fontmode = "1"  # no soft edges: an LED is on or off
        drawing.text((xy[0], xy[1] - self.top), text, font=self.font, fill=color)


def self_check():  # 'A' in 6x10 has a horizontal bar and fits its box
    font = PixelFont(__file__.replace("pixelfont.py", "fonts/6x10.bdf"))
    picture = Image.new("RGB", (6, 10))
    font.draw(picture, (0, 0), "A", (255, 255, 255))
    lit = [[picture.getpixel((x, y)) != (0, 0, 0) for x in range(6)] for y in range(10)]
    assert any(sum(row) >= 4 for row in lit), lit
    assert font.textlength("אבג") == 18 and len(font.glyphs) > 1000
    tight = PixelFont(__file__.replace("pixelfont.py", "fonts/6x10.bdf"), tight=True)
    assert tight.textlength("י") < font.textlength("י") and tight.textlength("ii") < 12
    picture = Image.new("RGB", (6, 10))
    tight.draw(picture, (0, 0), "i", (255, 255, 255))
    assert any(picture.getpixel((0, y)) != (0, 0, 0) for y in range(10))  # starts at the left edge
    import os
    if os.path.exists("C:/Windows/Fonts/arial.ttf"):  # a computer font: its ink starts on the top row, pixels are on or off
        arial = TrueTypeFont("C:/Windows/Fonts/arial.ttf", 13)
        picture = Image.new("RGB", (arial.textlength("Hל"), arial.height))
        arial.draw(picture, (0, 0), "Hל", (255, 0, 0))
        assert any(picture.getpixel((x, 0)) != (0, 0, 0) for x in range(picture.width))
        assert {picture.getpixel((x, y)) for x in range(picture.width) for y in range(picture.height)} == {(0, 0, 0), (255, 0, 0)}


if __name__ == "__main__":
    self_check()
    print("pixelfont OK")
