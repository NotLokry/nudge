"""Generate nudge.ico (16-256) from the tray icon design: coral circle on transparent."""
from pathlib import Path

from PIL import Image, ImageDraw

big = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
ImageDraw.Draw(big).ellipse((64, 64, 960, 960), fill="#F26B3A")  # same 4..60 of 64 proportions
out = Path(__file__).with_name("nudge.ico")
big.save(out, sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
print("wrote", out)
