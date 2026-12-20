"""Draws alfred/workflow/icon.png (512x512): a terminal window with a prompt and a chat bubble. Needs Pillow."""
import os
from PIL import Image, ImageDraw, ImageFilter

S = 4 * 512  # draw large, scale down for smooth edges
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
u = S / 512

def box(x0, y0, x1, y1):
    return [x0 * u, y0 * u, x1 * u, y1 * u]

# shadow
sh = Image.new("RGBA", (S, S), (0, 0, 0, 0))
ImageDraw.Draw(sh).rounded_rectangle(box(40, 58, 472, 470), radius=88 * u, fill=(0, 0, 0, 110))
img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14 * u)))
# window
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle(box(36, 44, 476, 460), radius=86 * u, fill=255)
body = Image.new("RGBA", (S, S), (28, 31, 40, 255))
ImageDraw.Draw(body).rectangle(box(0, 0, 512, 140), fill=(44, 48, 60, 255))
img.paste(body, (0, 0), mask)
for i, c in enumerate([(255, 95, 87), (254, 188, 46), (40, 200, 64)]):
    d.ellipse(box(84 + i * 46, 78, 110 + i * 46, 104), fill=c + (255,))
# tabs on the left (a sidebar of chats)
for i, a in enumerate([255, 150, 150]):
    d.rounded_rectangle(box(70, 172 + i * 58, 166, 206 + i * 58), radius=12 * u, fill=(120, 132, 160, a // 2 if i else 200))
# prompt chevron and cursor
d.line([(200 * u, 190 * u), (246 * u, 226 * u), (200 * u, 262 * u)], fill=(120, 220, 160, 255), width=int(26 * u), joint="curve")
d.rounded_rectangle(box(270, 240, 350, 264), radius=10 * u, fill=(120, 220, 160, 255))
# chat bubble
d.rounded_rectangle(box(236, 300, 452, 420), radius=40 * u, fill=(108, 140, 255, 255))
d.polygon([(280 * u, 412 * u), (262 * u, 452 * u), (320 * u, 416 * u)], fill=(108, 140, 255, 255))
for i in range(3):
    d.ellipse(box(286 + i * 50, 346, 314 + i * 50, 374), fill=(255, 255, 255, 255))
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "workflow", "icon.png")
img.resize((512, 512), Image.LANCZOS).save(out)
print(out)
