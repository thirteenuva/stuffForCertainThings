#!/usr/bin/env python3
"""
Cross-platform launcher for JamiesApp (Windows + macOS + Linux friendly).

Usage:
    python run.py
    Double-click on Windows (if .py files are associated with Python)
    Or after `pip install -e .` just run: jamiesapp

This adds the src directory to the path so the package runs without installation.
"""

import os
import sys

# Make sure we can import from src/ regardless of where run.py is executed from
project_root = os.path.dirname(os.path.abspath(__file__))
src_path = os.path.join(project_root, "src")
if src_path not in sys.path:
    sys.path.insert(0, src_path)

if __name__ == "__main__":
    try:
        from jamiesapp.ui.main_window import launch_gui
        print("Launching JamiesApp GUI...")
        launch_gui()
    except ImportError as e:
        print("Failed to import GUI. Make sure dependencies are installed:")
        print("    pip install -r requirements.txt")
        print(f"Error details: {e}")
        input("Press Enter to exit...")
    except Exception as e:
        print(f"Unexpected error launching GUI: {e}")
        input("Press Enter to exit...")
