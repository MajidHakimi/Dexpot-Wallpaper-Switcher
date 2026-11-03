"""
==============================================================================
Dexpot Multi-Desktop Wallpaper Switcher (Python 3.9+ Compatible)
==============================================================================
Purpose:
    Rotates 4 distinct random wallpapers across 4 Dexpot virtual desktops.
==============================================================================
"""

from __future__ import annotations
import logging
import random
import shutil
import time
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

# ==============================================================================
# 1. CONFIGURATION (CORRECTED PATHS)
# ==============================================================================

# SOURCE: The folder where your hundreds of wallpaper images live
SOURCE_DIRECTORY: Path = Path(r"D:\Posetive\Wallpaper\Selection")

# TARGET: The dedicated folder where active_1.jpg to active_4.jpg will be created
TARGET_DIRECTORY: Path = Path(r"D:\Posetive\Wallpaper\ActiveDesktops")

# Number of virtual desktops
DESKTOP_COUNT: int = 4

# Rotation interval in seconds (60 = 1 minute)
ROTATION_INTERVAL_SECONDS: int = 60

# Allowed image file formats
SUPPORTED_EXTENSIONS: Tuple[str, ...] = (".jpg", ".jpeg", ".png", ".bmp", ".webp")

# Create target directory and setup logging
TARGET_DIRECTORY.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(TARGET_DIRECTORY / "switcher.log", encoding="utf-8"),
        logging.StreamHandler()
    ]
)


# ==============================================================================
# 2. HELPER FUNCTIONS
# ==============================================================================

def get_available_images(source_dir: Path, valid_extensions: Tuple[str, ...]) -> List[Path]:
    """Finds all valid image files in the source folder."""
    if not source_dir.exists() or not source_dir.is_dir():
        logging.error(f"Source folder does not exist: {source_dir}")
        return []
    return [
        f for f in source_dir.iterdir()
        if f.is_file() and f.suffix.lower() in valid_extensions
    ]


def pick_unique_images(
    images: Sequence[Path],
    count: int,
    previous_selection: Dict[int, Path]
) -> List[Path]:
    """Selects 'count' distinct random images avoiding repeats from previous cycle."""
    if not images:
        return []

    if len(images) < count:
        return [random.choice(images) for _ in range(count)]

    prev_used = set(previous_selection.values())
    fresh_candidates = [img for img in images if img not in prev_used]

    if len(fresh_candidates) >= count:
        return random.sample(fresh_candidates, count)
    return random.sample(list(images), count)


def update_desktops_wallpapers(selected_images: List[Path], target_dir: Path, count: int) -> None:
    """Copies the picked images into active_1.jpg through active_4.jpg."""
    target_dir.mkdir(parents=True, exist_ok=True)
    
    for idx in range(1, count + 1):
        target_file = target_dir / f"active_{idx}.jpg"
        source_image = selected_images[idx - 1]
        try:
            shutil.copyfile(source_image, target_file)
            logging.info(f"Desktop {idx} updated -> {source_image.name}")
        except Exception as err:
            logging.error(f"Failed to copy to {target_file.name}: {err}")


# ==============================================================================
# 3. MAIN LOOP
# ==============================================================================

def main() -> None:
    logging.info("Dexpot Multi-Wallpaper Switcher running...")
    last_selection: Dict[int, Path] = {}

    while True:
        try:
            available_images = get_available_images(SOURCE_DIRECTORY, SUPPORTED_EXTENSIONS)
            
            if not available_images:
                logging.warning(f"No valid images found in: {SOURCE_DIRECTORY}")
            else:
                chosen_images = pick_unique_images(available_images, DESKTOP_COUNT, last_selection)
                if chosen_images:
                    update_desktops_wallpapers(chosen_images, TARGET_DIRECTORY, DESKTOP_COUNT)
                    last_selection = {i + 1: img for i, img in enumerate(chosen_images)}
        except Exception as loop_err:
            logging.error(f"Loop error: {loop_err}")

        time.sleep(ROTATION_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
