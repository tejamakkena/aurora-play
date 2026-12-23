"""Turn finished Rumpo renders into the app's image assets.

    python export_assets.py RENDER_DIR

Cutouts are trimmed to the character, padded a little, and saved at the
size the app draws them. The party scene behind the top
of the home screen has no transparency, so it is a JPEG. Needs Pillow.
"""
import json
import pathlib
import sys

from PIL import Image

OUT = pathlib.Path(__file__).resolve().parents[2] / "ios/GameLabController/Assets.xcassets/Rumpo"
INFO = {"author": "xcode", "version": 1}
WIDE = {"tv", "roadTrip"}
SIZE = 480  # the largest place a cutout is drawn, at three pixels per point


def imageset(name, filename):
    folder = OUT / f"rumpo-{name}.imageset"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "Contents.json").write_text(json.dumps(
        {"images": [{"filename": filename, "idiom": "universal"}], "info": INFO}, indent=2) + "\n")
    return folder / filename


def cutout(image, wide):
    """Trim to the character; square unless the picture sits in a wide card."""
    alpha = image.getchannel("A").point(lambda a: 255 if a > 8 else 0)
    image = image.crop(alpha.getbbox())
    pad = round(max(image.size) * 0.03)
    width, height = image.width + 2 * pad, image.height + 2 * pad
    if not wide:
        width = height = max(width, height)
    canvas = Image.new("RGBA", (width, height))
    canvas.paste(image, ((width - image.width) // 2, height - pad - image.height))
    canvas.thumbnail((SIZE, SIZE), Image.LANCZOS)
    return canvas


def main(source):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "Contents.json").write_text(json.dumps({"info": INFO}, indent=2) + "\n")
    for path in sorted(pathlib.Path(source).glob("*.png")):
        name = path.stem
        image = Image.open(path)
        if name == "hero":
            image.convert("RGB").save(imageset(name, f"rumpo-{name}.jpg"), quality=88, optimize=True)
        else:
            cutout(image.convert("RGBA"), name in WIDE).save(
                imageset(name, f"rumpo-{name}.png"), optimize=True)
        print(name)


if __name__ == "__main__":
    main(sys.argv[1])
