---
name: stability-and-interface
description: Enforce minimal complexity, zero hardcoding, and strict runtime/UI stability across all supported platforms
activation: always_on
---

# Engineering & Interface Stability Rules

## 1. No Overengineering
* **Keep It Simple and Direct:** Implement the simplest design that reliably solves the problem. Avoid speculative abstractions, unnecessary indirection, redundant helper layers, or heavy patterns where straightforward code suffices.
* **Respect Baseline Tooling:** Maintain direct Python 3.4+ compatibility and PyQt4/PyQt5 parity without inventing fragile runtime hacks when standard idioms exist.

## 2. Interface & UI Stability (Zero Hardcoding)
* **No Hardcoded Metadata or Content:** Never hardcode application versions (always resolve dynamically via `atlas.args`), file/directory paths, or environment assumptions inside UI classes (`src/atlas/ui/` and `src/atlas/display/`).
* **No Layout-Breaking Fixed Sizing:** Avoid `setFixedSize(...)` or hardcoded pixel/point overrides (such as inline HTML `font-size` in `QLabel` text) that ignore system font scaling, large-font DPI modes (Windows XP 120 DPI, Linux/BSD HiDPI), or multi-line error/status messages. Use minimum sizes and layout-driven geometry so text never clips or overlaps controls.
* **PyQt4 & Cross-Toolkit Discipline:** Never pass PyQt5-only keyword arguments to Qt layout/widget methods (e.g., use positional `layout.addWidget(widget, 1)` rather than `stretch=1`, which raises `TypeError` in PyQt4). Route all Qt imports through `atlas.compatibility.qt`.
* **Non-Blocking Event Loop & Clean States:** Never block the Qt GUI main thread with synchronous thread waits (`QThread.wait(...)` on interactive cancel), OS `QThread.terminate()`, or synchronous subprocess timeouts (`open_folder`). Ensure every UI state, label, and signal (`backup_cancelled`, `ERROR`, `IDLE`) matches actual user-visible behavior without dead code or unexpected window closes.

## 3. Cross-Platform & Build Safety
* **No Unverified Changes That Introduce Risk:** Before finalizing any edit, verify impact across all supported targets: Windows (XP SP3 x86 through 11), Python 3.4+ AST/stdlib constraints (`Path` vs `str`, no f-strings/var annotations, stdlib availability when PyInstaller excludes modules), Linux (Ubuntu 14.04 AppImage/DEB and modern Wayland/X11), and FreeBSD/GhostBSD (`.tar.gz` and `.pkg`).
