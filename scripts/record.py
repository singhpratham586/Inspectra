"""Encode the four real, manually stepped browser captures as an optimized GIF."""

from pathlib import Path

from PIL import Image

if __name__ == "__main__":
    frames = []
    for i in range(1, 5):
        with Image.open(Path("runs/capture") / f"frame{i}.png") as im:
            frames.append(im.convert("RGB").quantize(colors=192))
    frames[0].save(
        "docs/media/live.gif",
        save_all=True,
        append_images=frames[1:],
        loop=0,
        duration=[1850, 2450, 2200, 1700],
        optimize=True,
        disposal=1,
    )
