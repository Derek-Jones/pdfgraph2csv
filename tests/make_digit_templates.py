#!/usr/bin/env python3
"""Generate the digit templates embedded in pdfpoints/normalise/outlined_text/digits.py (_DIGIT_TEMPLATES),
and the templates of the shorter glyphs 'e' and '+' of e-notation labels
and the multiplication sign of "×10^n" multipliers (_SHORT_TEMPLATES,
Liberation Sans and DejaVu Sans; the 'e' of Latin Modern Roman), and the letter "x" set for that sign
(_LETTER_X).

Needs Pillow and the fonts below; the pdfpoints package itself does not.  Each digit
is rendered large, cropped to its ink, resampled to GW x GH cells (cell is
ink when more than half covered) and written as a hex bitmap plus the ink
aspect ratio (width / height).  Several fonts are used so that sans-serif,
serif and monospaced tick labels are all recognised.
"""
from PIL import Image, ImageDraw, ImageFont

GW, GH = 12, 16
FONTS = [
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",   # ~Arial/Helvetica
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",  # ~Times
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",   # ~Courier
]
# (Computer Modern's "e", at its 5 pt design and its 10 pt one)
LATIN_MODERN = [f"/usr/share/texmf/fonts/opentype/public/lm/lmroman{n}-regular.otf" for n in (5, 10)]


def template(font, ch):
    img = Image.new("L", (400, 400), 0)
    ImageDraw.Draw(img).text((50, 20), ch, font=font, fill=255)
    box = img.getbbox()
    ink = img.crop(box)
    w, h = ink.size
    small = ink.resize((GW, GH), Image.BOX)
    bits = "".join("1" if small.getpixel((x, y)) > 127 else "0"
                   for y in range(GH) for x in range(GW))
    return f"{int(bits, 2):0{GW * GH // 4}x}", w / h


def main():
    print(f"_DIGIT_TEMPLATES = [  # (char, aspect w/h, {GW}x{GH} bitmap rows top->bottom as hex)")
    for path in FONTS:
        font = ImageFont.truetype(path, 300)
        print("    # " + path.rsplit("/", 1)[-1])
        for ch in "0123456789":
            hx, asp = template(font, ch)
            print(f'    ("{ch}", {asp:.3f}, "{hx}"),')
    print("]")
    print()
    print("_SHORT_TEMPLATES = [")
    # (Liberation Sans for R's labels; DejaVu Sans for matplotlib's "1e-6"
    # multipliers drawn as outlines)
    for path in FONTS[:2]:
        font = ImageFont.truetype(path, 300)
        print("    # " + path.rsplit("/", 1)[-1])
        for ch in "e+\u00d7":
            hx, asp = template(font, ch)
            print('    ("{}", {:.3f}, "{}"),'.format(ch if ch.isascii() else f"\\u{ord(ch):04x}", asp, hx))
    for path in LATIN_MODERN:
        hx, asp = template(ImageFont.truetype(path, 300), "e")
        print("    # " + path.rsplit("/", 1)[-1])
        print(f'    ("e", {asp:.3f}, "{hx}"),')
    print("]")
    print()
    print("_LETTER_X = [")
    for path in FONTS[:2]:
        hx, asp = template(ImageFont.truetype(path, 300), "x")
        print("    # " + path.rsplit("/", 1)[-1])
        print(f'    ("\\u00d7", {asp:.3f}, "{hx}"),')
    print("]")


if __name__ == "__main__":
    main()
