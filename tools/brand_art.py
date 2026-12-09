"""Fufu Gamer profile picture (800x800) and banner (2048x1152) in the channel's yellow/red/black style."""
import math
import sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter

out = sys.argv[1]
IMPACT, ARIAL = "C:/Windows/Fonts/impact.ttf", "C:/Windows/Fonts/arialbd.ttf"
YEL, RED, BG1, BG2 = (255, 224, 0), (225, 6, 0), (18, 14, 40), (70, 18, 90)


def bg(w, h):
    im = Image.new("RGB", (w, h))
    px = im.load()
    cx, cy, r = w / 2, h / 2, math.hypot(w, h) / 2
    for y in range(h):
        for x in range(w):
            t = min(1, math.hypot(x - cx, y - cy) / r)
            px[x, y] = tuple(int(BG2[i] * (1 - t) + BG1[i] * t) for i in range(3))
    d = ImageDraw.Draw(im, "RGBA")
    for x in range(0, w, 32):  # faint pixel grid
        d.line([(x, 0), (x, h)], fill=(255, 255, 255, 10))
    for y in range(0, h, 32):
        d.line([(0, y), (w, y)], fill=(255, 255, 255, 10))
    return im


def text(d, xy, s, font, fill, stroke=8, anchor="mm"):
    d.text(xy, s, font=font, fill=fill, stroke_width=stroke, stroke_fill="black", anchor=anchor)


def glow(im, xy, s, font, color, radius=18):
    layer = Image.new("RGBA", im.size)
    ImageDraw.Draw(layer).text(xy, s, font=font, fill=color + (200,), anchor="mm")
    im.paste(layer.filter(ImageFilter.GaussianBlur(radius)), (0, 0), layer.filter(ImageFilter.GaussianBlur(radius)))


# profile: centre 800x800, YouTube crops to a circle
p = bg(800, 800)
d = ImageDraw.Draw(p, "RGBA")
d.ellipse([40, 40, 760, 760], outline=YEL, width=22)
d.ellipse([78, 78, 722, 722], outline=RED, width=8)
f = ImageFont.truetype(IMPACT, 330)
glow(p, (400, 360), "FG", f, YEL)
text(d, (400, 360), "FG", f, YEL, stroke=12)
d.rounded_rectangle([210, 530, 590, 630], radius=50, fill=RED, outline="black", width=6)
text(d, (400, 580), "GAMER", ImageFont.truetype(IMPACT, 86), "white", stroke=4)
p.save(f"{out}/profile.png")

# banner: everything important inside the 1235x338 safe area at the centre
b = bg(2048, 1152)
d = ImageDraw.Draw(b, "RGBA")
for i, c in enumerate([YEL, RED, YEL]):  # diagonal stripes at both ends (outside the safe area on mobile)
    o = i * 70
    d.polygon([(0, 300 + o), (0, 360 + o), (420, 1152), (360, 1152)], fill=c + (230,))
    d.polygon([(2048, 852 - o), (2048, 792 - o), (1628, 0), (1688, 0)], fill=c + (230,))
f = ImageFont.truetype(IMPACT, 200)
glow(b, (1024, 540), "FUFU GAMER", f, YEL, 24)
text(d, (1024, 540), "FUFU GAMER", f, YEL, stroke=12)
tag = "DAILY GAMING NEWS  •  UPDATES  •  HIDDEN DETAILS"
ft = ImageFont.truetype(ARIAL, 38)
tw = d.textlength(tag, font=ft)
d.rounded_rectangle([1024 - tw / 2 - 34, 650, 1024 + tw / 2 + 34, 712], radius=31, fill=RED, outline="black", width=4)
d.text((1024, 681), tag, font=ft, fill="white", anchor="mm")
b.save(f"{out}/banner.png")
print("ok")
