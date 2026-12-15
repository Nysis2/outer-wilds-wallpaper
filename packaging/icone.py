# Icône : Soleil orangé et petite planète, sur fond spatial (dessinée, aucune image du jeu)
import sys
from PIL import Image, ImageDraw, ImageFilter
S = 256
im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(im)
d.ellipse((8, 8, S - 8, S - 8), fill=(10, 12, 30, 255))
glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
ImageDraw.Draw(glow).ellipse((48, 48, 208, 208), fill=(255, 140, 40, 200))
im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(18)))
d = ImageDraw.Draw(im)
d.ellipse((70, 70, 186, 186), fill=(255, 170, 60, 255))
d.ellipse((92, 88, 150, 140), fill=(255, 210, 120, 255))
d.ellipse((176, 160, 222, 206), fill=(90, 160, 120, 255))
d.arc((30, 30, 226, 226), 200, 330, fill=(180, 200, 255, 160), width=3)
im.save(sys.argv[1], sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
