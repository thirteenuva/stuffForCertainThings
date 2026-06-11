#!/usr/bin/env python3
"""
Cross-platform standalone packager for JamiesApp using PyInstaller.

Produces:
  - Windows: JamiesApp.exe (onefile)
  - macOS:   JamiesApp.app (onefile .app bundle)

Run from the project root (where this file lives):
    python build.py

Prerequisites (install in a clean virtual environment):
    pip install pyinstaller pyserial matplotlib requests

This script:
- Bundles the entire src/ layout + data files.
- Includes the local web dashboard (no Python needed on target machine).
- Handles platform differences automatically.
- Produces a single artifact that can be copied to a USB stick and run.

Notes on ubiquity and conflicts:
- The resulting executable contains its own Python runtime → no system Python conflicts.
- Serial ports: User still needs the correct USB-RS232 driver (CH340, FTDI, etc.).
  On Windows this is usually plug-and-play after driver install.
  On macOS you may need to allow the app in Security & Privacy the first time.
- Tkinter is bundled by PyInstaller on both platforms when using the standard Python.
- If you see "port already in use" or permission issues, close other terminal programs.
- For maximum compatibility, build on the oldest Windows 10 / macOS version you support.
- The web dashboard (port 8080 by default) works from any browser on the shop LAN,
  including phones and tablets — no installation required on those devices.

After building:
  Windows: dist/JamiesApp.exe
  macOS:   dist/JamiesApp.app  (drag to Applications or run directly)
"""

import os
import sys
import platform
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.resolve()
SRC_DIR = PROJECT_ROOT / "src"
DATA_DIR = PROJECT_ROOT / "src" / "jamiesapp" / "data"
DIST_DIR = PROJECT_ROOT / "dist"

def run_pyinstaller(args: list[str]):
    """Run PyInstaller with the given arguments."""
    cmd = [sys.executable, "-m", "PyInstaller"] + args
    print("Running:", " ".join(cmd))
    result = subprocess.run(cmd, cwd=PROJECT_ROOT)
    if result.returncode != 0:
        print("PyInstaller failed with exit code", result.returncode)
        sys.exit(result.returncode)

def build():
    DIST_DIR.mkdir(exist_ok=True)

    # Common PyInstaller options for a clean, self-contained app
    common = [
        "--clean",
        "--noconfirm",
        "--onefile",                    # Single executable / .app for easy distribution
        "--name", "JamiesApp",
        "--add-data", f"{DATA_DIR}{os.pathsep}jamiesapp/data",  # Bundle tools.json etc.
        "--hidden-import", "serial.tools.list_ports",
        "--hidden-import", "serial.win32",   # Windows serial backend
        # Tkinter is usually auto-detected, but be explicit for some builds
        "--hidden-import", "tkinter",
        "--hidden-import", "tkinter.ttk",
        # Include the monitoring web assets (all in the Python code)
    ]

    if platform.system() == "Windows":
        # Windows-specific
        common += [
            "--icon", "NONE",           # Add a real .ico later if desired
            "--add-data", f"{SRC_DIR}{os.pathsep}src",  # Ensure full package
        ]
        entry = str(SRC_DIR / "jamiesapp" / "__main__.py")
        run_pyinstaller(common + ["--windowed", entry])  # --windowed hides console on win

    elif platform.system() == "Darwin":  # macOS
        common += [
            "--icon", "NONE",
            # macOS bundle identifier (change if you distribute publicly)
            "--osx-bundle-identifier", "com.jamiesapp.mycenter0",
            # For .app we usually want --windowed so no terminal window pops
        ]
        entry = str(SRC_DIR / "jamiesapp" / "__main__.py")
        run_pyinstaller(common + ["--windowed", entry])

    else:
        print("Unsupported platform for this build script:", platform.system())
        print("You can still run: python -m PyInstaller ... manually.")
        sys.exit(1)

    print("\nBuild complete. Artifacts are in:", DIST_DIR)
    if platform.system() == "Windows":
        print("  → dist/JamiesApp.exe")
    else:
        print("  → dist/JamiesApp.app  (right-click → Show Package Contents if needed)")
    print("\nCopy the artifact to a USB drive. No Python installation required on the target machine.")
    print("Run the web dashboard from the packaged app (it starts automatically when you use the monitoring features).")

if __name__ == "__main__":
    build()