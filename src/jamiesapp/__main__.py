"""
Entry point for JamiesApp.

Industrial-grade entry point with monitoring and notifications.
Run with: python -m jamiesapp   (or double-click run.bat on Windows)
"""

import sys

from .config import config, save_config
from .core.machine import MACHINE
from .core.operations import FaceOp, PocketOp
from .dnc.drip_sender import create_mycenter_drip_sender
from .monitoring import create_monitor


def main():
    print("=== JamiesApp — Mycenter-0 Companion ===")
    print(f"Machine: {MACHINE.name}")
    print(f"Control: {MACHINE.control}")
    print(f"Config loaded from: {config.__class__.__module__} (user data in JamiesAppData)")
    print("Memory bypass via Turbo Drip Feed + industrial monitoring/notifications enabled.\n")

    # Ensure config is saved on first run (industrial best practice)
    save_config(config)

    # Demo: create a face and a pocket using the new core
    face = FaceOp(
        width=120,
        length=90,
        depth=1.5,
        tool_dia=10,
        rpm=2000,
        feed=350,
        z_step=0.6,
    )

    pocket = PocketOp(
        width=50,
        length=40,
        depth=4.0,
        tool_dia=6,
        rpm=2200,
        feed=280,
        z_step=1.0,
    )

    print("--- Face example (first 12 lines) ---")
    face_lines = face.generate_lines()
    for line in face_lines[:12]:
        print(line)
    print("...")

    print("\n--- Pocket example (first 12 lines) ---")
    pocket_lines = pocket.generate_lines()
    for line in pocket_lines[:12]:
        print(line)
    print("...")

    # Job planner demo
    from .core.planner import JobPlanner
    planner = JobPlanner()
    ops = planner.plan("face the top then pocket a 50x40 recess 3mm deep", 
                       {"width": 120, "length": 90, "depth": 4})
    print("\n--- Job Planner result ---")
    print(planner.to_summary(ops))
    print(planner.estimate_memory(ops))

    # Memory estimate demo
    from .core.postprocessor import estimate_memory_impact
    est = estimate_memory_impact(face_lines)
    print(f"\nFace memory estimate: ~{est['full_approx_kb']} KB, {est['full_blocks']} blocks")
    if est["recommend_drip_feed"]:
        print(">>> RECOMMEND TURBO DRIP FEED <<<")

    # DNC demo (will fail gracefully if no serial / no port)
    print("\n--- Turbo Drip Demo (dry run — no real hardware) ---")
    try:
        # On real macOS with a USB-serial adapter this would be something like /dev/tty.usbserial-*
        sender = create_mycenter_drip_sender(port="SIMULATE", turbo=True)
        # We don't actually connect in simulate mode
        print("Drip sender created (SIMULATE mode).")
        print("In the real app this will connect and stream with proper XON/XOFF + turbo mode.")
    except Exception as e:
        print(f"DNC module note: {e}")

    print("\nNext steps in the app:")
    print("  - Full Tkinter GUI with live preview")
    print("  - Real serial Turbo Drip Feed panel")
    print("  - Tool library + more operations")
    print("\nRun the GUI once it's wired up with: python -m jamiesapp.gui")

    # Placeholder for future GUI launch
    if "--gui" in sys.argv or len(sys.argv) == 1:
        print("\nLaunching GUI (cross-platform)...")
        try:
            from .ui.main_window import launch_gui
            launch_gui()
        except Exception as e:
            print(f"GUI launch failed: {e}")
            print("Try: python run.py   or install with: pip install -e .")
            print("You can still use the core via Python import.")


if __name__ == "__main__":
    main()
