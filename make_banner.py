"""Перегенерировать баннер: python make_banner.py (нужен Pillow)."""
import random
from PIL import Image, ImageDraw, ImageFont
import config

B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
im = Image.new("RGB", (1200, 420), "#f6f4ff")
d = ImageDraw.Draw(im)
random.seed(3)
for _ in range(90):
    x, y, r = random.randrange(1200), random.randrange(420), random.randrange(2, 7)
    d.ellipse((x, y, x + r, y + r), fill="#c9c0ff")
d.rounded_rectangle((760, 70, 1140, 350), 36, fill="#6b4ef0")
d.text((950, 210), config.SHOP_NAME[:1], font=ImageFont.truetype(B, 180), fill="white", anchor="mm")
d.text((70, 110), "Цифровой магазин", font=ImageFont.truetype(B, 34), fill="#6b4ef0")
d.text((70, 180), config.SHOP_NAME, font=ImageFont.truetype(B, 68), fill="#16123a")
d.text((70, 280), "Подписки и сервисы", font=ImageFont.truetype(B, 34), fill="#4b4770")
for i, x in enumerate(range(20, 1200, 60)):
    d.ellipse((x, 14, x + 16, 36), fill=["#ff5a6a", "#ffc53d", "#35c77b", "#4a8cff"][i % 4])
d.line((0, 14, 1200, 14), fill="#555", width=2)
im.save(config.ROOT / "assets" / "banner.png")
