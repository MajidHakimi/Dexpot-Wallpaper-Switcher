
import logging
import os
import random
import time
import uuid
from pathlib import Path

from PIL import Image, ImageOps

# Configuration
SOURCE_DIR = Path(r"D:\Posetive\Wallpaper\Selection")
TARGET_DIR = Path(r"D:\Posetive\Wallpaper\ActiveDesktops_TEST")

ROTATION_INTERVAL_SECONDS = 60
DESKTOP_COUNT = 4
SCREEN_WIDTH = 1920
SCREEN_HEIGHT = 1080

WALLPAPER_MODE = "FIT"  # FIT, FILL, STRETCH, CENTER
BACKGROUND_COLOR = "black"
JPEG_QUALITY = 95

SUPPORTED_FORMATS = {
    ".jpg", ".jpeg", ".png", ".bmp", ".webp"
}

TARGET_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    filename=str(TARGET_DIR / "switcher.log"),
    level=logging.INFO,
    format="%(asctime)s %(levelname)s - %(message)s",
)

logger = logging.getLogger("wallpaper_switcher")

SCREEN_SIZE = (SCREEN_WIDTH, SCREEN_HEIGHT)
VALID_MODES = {"FIT", "FILL", "STRETCH", "CENTER"}


def get_images():
    """Return supported source images."""
    if not SOURCE_DIR.is_dir():
        logger.warning("Source directory does not exist: %s", SOURCE_DIR)
        return []

    try:
        return [
            path
            for path in SOURCE_DIR.iterdir()
            if path.is_file()
            and path.suffix.lower() in SUPPORTED_FORMATS
        ]
    except OSError:
        logger.exception("Failed to scan source directory")
        return []


def render_image(source_path: Path, temp_path: Path):
    """Render an image onto a fixed-size RGB canvas."""
    if WALLPAPER_MODE not in VALID_MODES:
        raise ValueError(f"Unsupported mode: {WALLPAPER_MODE}")

    with Image.open(source_path) as opened:
        # Apply EXIF orientation and create an independent RGB image.
        oriented = ImageOps.exif_transpose(opened)
        try:
            img = oriented.convert("RGB")
        finally:
            if oriented is not opened:
                oriented.close()

    try:
        with Image.new(
            "RGB", SCREEN_SIZE, BACKGROUND_COLOR
        ) as canvas:

            if WALLPAPER_MODE == "STRETCH":
                resized = img.resize(
                    SCREEN_SIZE,
                    Image.Resampling.LANCZOS,
                )
                try:
                    canvas.paste(resized, (0, 0))
                finally:
                    resized.close()

            elif WALLPAPER_MODE == "FILL":
                resized = ImageOps.fit(
                    img,
                    SCREEN_SIZE,
                    method=Image.Resampling.LANCZOS,
                )
                try:
                    canvas.paste(resized, (0, 0))
                finally:
                    resized.close()

            else:
                # FIT and CENTER both preserve the aspect ratio.
                # CENTER also avoids enlarging small source images.
                if WALLPAPER_MODE == "CENTER":
                    scale = min(
                        1.0,
                        SCREEN_WIDTH / img.width,
                        SCREEN_HEIGHT / img.height,
                    )
                    size = (
                        max(1, round(img.width * scale)),
                        max(1, round(img.height * scale)),
                    )
                    resized = (
                        img.copy()
                        if size == img.size
                        else img.resize(
                            size, Image.Resampling.LANCZOS
                        )
                    )
                else:
                    resized = ImageOps.contain(
                        img,
                        SCREEN_SIZE,
                        method=Image.Resampling.LANCZOS,
                    )

                try:
                    x = (SCREEN_WIDTH - resized.width) // 2
                    y = (SCREEN_HEIGHT - resized.height) // 2
                    canvas.paste(resized, (x, y))
                finally:
                    resized.close()

            canvas.save(
                temp_path,
                format="JPEG",
                quality=JPEG_QUALITY,
                optimize=False,
            )

    finally:
        img.close()


def process_and_replace(source_path: Path, target_path: Path):
    """Write a complete temporary JPEG, then atomically replace target."""
    temp_path = TARGET_DIR / (
        f".{target_path.stem}.{uuid.uuid4().hex}.tmp"
    )

    try:
        render_image(source_path, temp_path)
        os.replace(temp_path, target_path)

        logger.info(
            "Updated %s from %s using %s",
            target_path.name,
            source_path.name,
            WALLPAPER_MODE,
        )

    finally:
        # Remove leftover temp files if rendering or replacement fails.
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            logger.exception("Could not remove temporary file: %s", temp_path)


def update_wallpapers(images):
    selected = random.sample(
        images,
        min(DESKTOP_COUNT, len(images)),
    )

    for desktop_index, source_path in enumerate(selected, start=1):
        target_path = TARGET_DIR / f"active_{desktop_index}.jpg"

        try:
            process_and_replace(source_path, target_path)
        except Exception:
            logger.exception(
                "Failed to update desktop %s from %s",
                desktop_index,
                source_path,
            )


def main():
    logger.info(
        "Switcher started: mode=%s, interval=%s seconds",
        WALLPAPER_MODE,
        ROTATION_INTERVAL_SECONDS,
    )

    while True:
        started = time.monotonic()

        try:
            images = get_images()

            if len(images) >= DESKTOP_COUNT:
                update_wallpapers(images)
            else:
                logger.warning(
                    "Not enough images: found %s, need %s",
                    len(images),
                    DESKTOP_COUNT,
                )

        except Exception:
            logger.exception("Unexpected error in rotation cycle")

        elapsed = time.monotonic() - started
        time.sleep(max(0, ROTATION_INTERVAL_SECONDS - elapsed))


if __name__ == "__main__":
    main()
