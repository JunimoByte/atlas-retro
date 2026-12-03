"""Atlas | Archive | Filter Management.

Handles file filtering, blacklist logic, and file validation for backups.
"""

# =============================================================================
# IMPORTS
# =============================================================================

import logging
import os
from pathlib import Path
from typing import Callable, Generator, List, Optional, Tuple

from atlas.backup.disk import safe_scandir
from atlas.lib.read import load_json

# =============================================================================
# LOGGING
# =============================================================================

LOGGER = logging.getLogger(__name__)

# =============================================================================
# BLACKLIST CONFIGURATION
# =============================================================================

try:
    BLACKLIST_JSON = load_json("blacklist.json")
    SKIP_FOLDERS = {f.lower() for f in BLACKLIST_JSON.get("SKIP_FOLDERS", [])}
    SKIP_FILE_EXTENSION = {
        ext.lower() for ext in BLACKLIST_JSON.get("SKIP_FILE_EXTENSION", [])
    }
    SKIP_FILE_WITH_EXTENSION = {
        ext.lower(): {name.lower() for name in names}
        for ext, names in BLACKLIST_JSON.get(
            "SKIP_FILE_WITH_EXTENSION", {}
        ).items()
    }
except Exception as error:
    LOGGER.error("Failed to load blacklist.json: {}".format(error))
    raise RuntimeError(
        "Failed to load required blacklist configuration"
    ) from error

# =============================================================================
# CONSTANTS
# =============================================================================

MAX_FILE_SIZE = 25 * 1024**3
MAX_DIR_DEPTH = 50

# =============================================================================
# FUNCTIONS
# =============================================================================


def scan_files(  # noqa: C901
    source_paths: List[Path],
    cancel_callback: Optional[Callable[[], bool]] = None,
) -> Generator[Tuple[Path, Path], None, None]:
    """Walk directories and yield (source_root, file_path) pairs to compress.

    Skip blacklisted folders, blacklisted file extensions, symlinks,
    unreadable files, huge files, and Windows alternate data streams.

    Yielding the source root alongside the file path avoids downstream
    callers needing to re-resolve which source directory a file belongs to.

    Args:
        source_paths (List[Path]): List of directory paths to scan.
        cancel_callback (Optional[Callable[[], bool]]): Function to
            check for cancellation.

    Yields:
        Tuple[Path, Path]: (source_root, file_path) pairs.

    """
    for source_path in source_paths:
        try:
            root_path = Path(source_path)
            if not root_path.exists() or not root_path.is_dir():
                continue
        except OSError:
            continue

        stack = [(str(root_path), 0)]
        visited_dirs = set()
        try:
            visited_dirs.add(
                os.path.normcase(os.path.realpath(str(root_path)))
            )
        except OSError:
            visited_dirs.add(os.path.normcase(os.path.abspath(str(root_path))))

        while stack:
            if cancel_callback and cancel_callback():
                return

            current_dir, depth = stack.pop()
            if depth > MAX_DIR_DEPTH:
                LOGGER.warning(
                    "Exceeded maximum directory depth (%d) at %s",
                    MAX_DIR_DEPTH,
                    current_dir,
                )
                continue

            try:
                with safe_scandir(current_dir) as entries:
                    for entry in entries:
                        if cancel_callback and cancel_callback():
                            return

                        try:
                            if entry.is_dir(follow_symlinks=False):
                                if entry.name.lower() not in SKIP_FOLDERS:
                                    dir_path = os.path.join(
                                        current_dir, entry.name
                                    )
                                    try:
                                        real_dir = os.path.normcase(
                                            os.path.realpath(dir_path)
                                        )
                                    except OSError:
                                        real_dir = os.path.normcase(
                                            os.path.abspath(dir_path)
                                        )
                                    if real_dir not in visited_dirs:
                                        visited_dirs.add(real_dir)
                                        stack.append((dir_path, depth + 1))
                            elif entry.is_file(follow_symlinks=False):
                                file_name = entry.name
                                _, file_ext = os.path.splitext(file_name)
                                file_ext = file_ext.lower()

                                if file_ext in SKIP_FILE_EXTENSION:
                                    continue

                                if (
                                    file_ext in SKIP_FILE_WITH_EXTENSION
                                    and file_name.lower()
                                    in SKIP_FILE_WITH_EXTENSION[file_ext]
                                ):
                                    continue

                                if os.name == "nt" and ":" in file_name:
                                    continue

                                # Note: A TOCTOU (Time of Check, Time of Use)
                                # race condition exists here. The file size or
                                # contents could change between this stat()
                                # call and the moment the ZIP writer opens it.
                                # This is expected and acceptable for live
                                # browser profiles. The downstream
                                # _write_file_to_zip() is built to handle
                                # ordinary OSErrors safely when files change
                                # or disappear during backup.
                                stat_info = entry.stat(follow_symlinks=False)

                                if stat_info.st_size > MAX_FILE_SIZE:
                                    continue

                                yield root_path, Path(current_dir) / file_name
                        except OSError as error:
                            LOGGER.debug(
                                "Scandir entry error for %s: %s",
                                getattr(entry, "path", "<unknown>"),
                                error,
                            )
                            continue
            except OSError as error:
                LOGGER.debug("Scandir error for %s: %s", current_dir, error)
                continue
