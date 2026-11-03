
import json
import logging
import os
import random
import time
import uuid
from pathlib import Path

from PIL import Image, ImageOps


# ============================================================
# 1. CONFIGURATION
# ============================================================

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
    ".jpg",
    ".jpeg",
    ".png",
    ".bmp",
    ".webp",
}

SHUFFLE_STATE_FILE = TARGET_DIR / "shuffle_state.json"
SHUFFLE_STATE_VERSION = 1

SCREEN_SIZE = (SCREEN_WIDTH, SCREEN_HEIGHT)

VALID_MODES = {
    "FIT",
    "FILL",
    "STRETCH",
    "CENTER",
}


# ============================================================
# 2. INITIALIZATION AND LOGGING
# ============================================================

TARGET_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    filename=str(TARGET_DIR / "switcher.log"),
    level=logging.INFO,
    format="%(asctime)s %(levelname)s - %(message)s",
)

logger = logging.getLogger("wallpaper_switcher")


# ============================================================
# 3. SOURCE IMAGE DISCOVERY
# ============================================================

def get_images():
    """Return supported image files from the source directory."""

    if not SOURCE_DIR.is_dir():
        logger.warning(
            "Source directory does not exist: %s",
            SOURCE_DIR,
        )
        return []

    try:
        images = [
            path
            for path in SOURCE_DIR.iterdir()
            if path.is_file()
            and path.suffix.lower() in SUPPORTED_FORMATS
        ]

        return sorted(
            images,
            key=lambda path: path.name.casefold(),
        )

    except OSError:
        logger.exception("Failed to scan source directory")
        return []


def image_key(path: Path) -> str:
    """Return a normalized unique key for an image path."""

    return str(path.resolve()).casefold()


# ============================================================
# 4. SHUFFLE BAG - PERSISTENT RANDOM SELECTION
# ============================================================

def load_shuffle_state(images):
    """
    Load and reconcile the persistent shuffle bag.

    - Previously selected images remain excluded until the bag
      is exhausted.
    - New images are added to the remaining bag.
    - Deleted images are removed.
    - The last selected image is remembered.
    """

    available = {
        image_key(path): path
        for path in images
    }

    known_images = set()
    remaining = []
    last_image = None

    if SHUFFLE_STATE_FILE.exists():

        try:
            with SHUFFLE_STATE_FILE.open(
                "r",
                encoding="utf-8",
            ) as file:

                state = json.load(file)

            if state.get("version") != SHUFFLE_STATE_VERSION:
                raise ValueError(
                    "Unsupported shuffle state version"
                )

            known_images = set(
                state.get("known_images", [])
            )

            last_image = state.get("last_image")

            # Retain only existing and unique images.
            seen = set()

            for key in state.get("remaining", []):

                if key in available and key not in seen:

                    remaining.append(key)
                    seen.add(key)

            # Add newly discovered images.
            new_images = (
                set(available) - known_images
            )

            new_images = list(new_images)

            random.shuffle(new_images)

            remaining.extend(new_images)

            if new_images:
                logger.info(
                    "New images discovered: %s",
                    len(new_images),
                )

            removed_count = len(
                known_images - set(available)
            )

            if removed_count:
                logger.info(
                    "Images removed from source: %s",
                    removed_count,
                )

        except Exception:

            logger.exception(
                "Could not load shuffle state. "
                "Creating a new shuffle bag."
            )

            known_images = set()
            remaining = list(available)
            last_image = None

            random.shuffle(remaining)

    else:

        # First run: put every available image in the bag.
        remaining = list(available)

        random.shuffle(remaining)

        logger.info(
            "Initial shuffle bag created with %s images",
            len(remaining),
        )

    return remaining, last_image, set(available)


def save_shuffle_state(
    remaining,
    last_image,
    known_images,
):
    """Save shuffle state atomically."""

    state = {
        "version": SHUFFLE_STATE_VERSION,
        "remaining": remaining,
        "last_image": last_image,
        "known_images": sorted(known_images),
    }

    temp_path = TARGET_DIR / (
        f".shuffle_state.{uuid.uuid4().hex}.tmp"
    )

    try:

        with temp_path.open(
            "w",
            encoding="utf-8",
        ) as file:

            json.dump(
                state,
                file,
                ensure_ascii=False,
                indent=2,
            )

        os.replace(
            temp_path,
            SHUFFLE_STATE_FILE,
        )

    except Exception:

        logger.exception(
            "Could not save shuffle state"
        )

        try:
            temp_path.unlink(missing_ok=True)

        except OSError:
            logger.exception(
                "Could not remove temporary shuffle state file"
            )


def select_next_images(images):
    """
    Select unique images using a persistent shuffle bag.

    The next bag avoids immediately repeating the last image
    from the previous bag whenever possible.
    """

    remaining, last_image, known_images = (
        load_shuffle_state(images)
    )

    available = {
        image_key(path): path
        for path in images
    }

    selected = []
    selected_keys = set()

    while len(selected) < DESKTOP_COUNT:

        if not remaining:

            # Refill the bag without repeating images
            # already selected in this rotation.
            candidates = [
                key
                for key in available
                if key not in selected_keys
            ]

            # Avoid repeating the previous image
            # at the boundary of two shuffle cycles.
            if (
                last_image in candidates
                and len(candidates) > 1
            ):
                candidates.remove(last_image)

            random.shuffle(candidates)

            remaining = candidates

        if not remaining:
            break

        key = remaining.pop()

        if key not in available:
            continue

        selected.append(available[key])

        selected_keys.add(key)

        last_image = key

    # Save the new state before processing output images.
    save_shuffle_state(
        remaining,
        last_image,
        known_images,
    )

    logger.info(
        "Shuffle selection: selected=%s, remaining=%s",
        len(selected),
        len(remaining),
    )

    return selected


# ============================================================
# 5. IMAGE RENDERING
# ============================================================

def render_image(source_path: Path, temp_path: Path):
    """Render an image onto a fixed-size RGB canvas."""

    if WALLPAPER_MODE not in VALID_MODES:
        raise ValueError(
            f"Unsupported mode: {WALLPAPER_MODE}"
        )

    with Image.open(source_path) as opened:

        # Apply EXIF orientation.
        oriented = ImageOps.exif_transpose(opened)

        try:

            # Correctly handle transparent PNG and other images.
            if (
                "A" in oriented.getbands()
                or "transparency" in oriented.info
            ):

                rgba = oriented.convert("RGBA")

                try:

                    img = Image.new(
                        "RGB",
                        rgba.size,
                        BACKGROUND_COLOR,
                    )

                    img.paste(
                        rgba,
                        (0, 0),
                        rgba.getchannel("A"),
                    )

                finally:
                    rgba.close()

            else:

                img = oriented.convert("RGB")

        finally:

            if oriented is not opened:
                oriented.close()

    try:

        with Image.new(
            "RGB",
            SCREEN_SIZE,
            BACKGROUND_COLOR,
        ) as canvas:

            # ------------------------------------------------
            # STRETCH
            # ------------------------------------------------

            if WALLPAPER_MODE == "STRETCH":

                resized = img.resize(
                    SCREEN_SIZE,
                    Image.Resampling.LANCZOS,
                )

                try:
                    canvas.paste(
                        resized,
                        (0, 0),
                    )

                finally:
                    resized.close()

            # ------------------------------------------------
            # FILL
            # ------------------------------------------------

            elif WALLPAPER_MODE == "FILL":

                resized = ImageOps.fit(
                    img,
                    SCREEN_SIZE,
                    method=Image.Resampling.LANCZOS,
                )

                try:
                    canvas.paste(
                        resized,
                        (0, 0),
                    )

                finally:
                    resized.close()

            # ------------------------------------------------
            # FIT AND CENTER
            # ------------------------------------------------

            else:

                if WALLPAPER_MODE == "CENTER":

                    scale = min(
                        1.0,
                        SCREEN_WIDTH / img.width,
                        SCREEN_HEIGHT / img.height,
                    )

                    size = (
                        max(
                            1,
                            round(img.width * scale),
                        ),
                        max(
                            1,
                            round(img.height * scale),
                        ),
                    )

                    resized = (
                        img.copy()
                        if size == img.size
                        else img.resize(
                            size,
                            Image.Resampling.LANCZOS,
                        )
                    )

                else:

                    resized = ImageOps.contain(
                        img,
                        SCREEN_SIZE,
                        method=Image.Resampling.LANCZOS,
                    )

                try:

                    x = (
                        SCREEN_WIDTH - resized.width
                    ) // 2

                    y = (
                        SCREEN_HEIGHT - resized.height
                    ) // 2

                    canvas.paste(
                        resized,
                        (x, y),
                    )

                finally:
                    resized.close()

            # Save final output as JPEG.
            canvas.save(
                temp_path,
                format="JPEG",
                quality=JPEG_QUALITY,
                optimize=False,
            )

    finally:
        img.close()


# ============================================================
# 6. SAFE FILE REPLACEMENT
# ============================================================

def process_and_replace(
    source_path: Path,
    target_path: Path,
):
    """
    Render a complete temporary JPEG and atomically
    replace the destination file.
    """

    temp_path = TARGET_DIR / (
        f".{target_path.stem}.{uuid.uuid4().hex}.tmp"
    )

    try:

        render_image(
            source_path,
            temp_path,
        )

        os.replace(
            temp_path,
            target_path,
        )

        logger.info(
            "Updated %s from %s using %s",
            target_path.name,
            source_path.name,
            WALLPAPER_MODE,
        )

    finally:

        try:

            temp_path.unlink(
                missing_ok=True
            )

        except OSError:

            logger.exception(
                "Could not remove temporary file: %s",
                temp_path,
            )


# ============================================================
# 7. UPDATE FOUR DESKTOP WALLPAPERS
# ============================================================

def update_wallpapers(images):
    """Select and update wallpapers for all desktops."""

    selected = select_next_images(images)

    for desktop_index, source_path in enumerate(
        selected,
        start=1,
    ):

        target_path = (
            TARGET_DIR
            / f"active_{desktop_index}.jpg"
        )

        try:

            process_and_replace(
                source_path,
                target_path,
            )

        except Exception:

            logger.exception(
                "Failed to update desktop %s from %s",
                desktop_index,
                source_path,
            )


# ============================================================
# 8. MAIN ROTATION LOOP
# ============================================================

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

            logger.exception(
                "Unexpected error in rotation cycle"
            )

        elapsed = (
            time.monotonic() - started
        )

        sleep_time = max(
            0,
            ROTATION_INTERVAL_SECONDS - elapsed,
        )

        time.sleep(sleep_time)


# ============================================================
# 9. ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()
