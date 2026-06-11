"""
Basic Tkinter GUI for JamiesApp.

This is the start of the real application UI.
- Simple operation editors (Face + Pocket for now)
- Live (text) code preview + memory estimate
- Turbo Drip Feed panel with connect + send buttons
"""

import tkinter as tk
from tkinter import scrolledtext, ttk, messagebox
from tkinter import filedialog
import datetime

from ..core.machine import MACHINE
from ..core.operations import FaceOp, PocketOp
from ..core.postprocessor import estimate_memory_impact, compact_for_drip
from ..core.planner import JobPlanner
from ..dnc.drip_sender import create_mycenter_drip_sender, DripConfig
from ..monitoring import create_monitor
from ..config import config, save_config


class JamiesAppGUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("JamiesApp — Mycenter-0 Turbo Companion")
        root.geometry("1100x750")

        self.notebook = ttk.Notebook(root)
        self.notebook.pack(fill="both", expand=True, padx=8, pady=8)

        # Tabs
        self._build_operations_tab()
        self._build_preview_tab()
        self._build_dnc_tab()

        # Status bar
        self.status = tk.StringVar(value="Ready. Generate a job then use Turbo Drip Feed to bypass memory limits.")
        tk.Label(root, textvariable=self.status, anchor="w", relief="sunken").pack(fill="x", side="bottom")

        # Current generated program (for DNC)
        self.current_lines: list[str] = []
        self.current_compact_lines: list[str] = []

    def _build_operations_tab(self):
        frame = ttk.Frame(self.notebook)
        self.notebook.add(frame, text="Operations")

        # Left: Face controls
        face_frame = ttk.LabelFrame(frame, text="Face Milling")
        face_frame.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")

        self.face_vars = {
            "width": tk.DoubleVar(value=120.0),
            "length": tk.DoubleVar(value=90.0),
            "depth": tk.DoubleVar(value=1.5),
            "tool_dia": tk.DoubleVar(value=10.0),
            "rpm": tk.IntVar(value=2000),
            "feed": tk.DoubleVar(value=350.0),
            "z_step": tk.DoubleVar(value=0.6),
        }

        row = 0
        for label, var in self.face_vars.items():
            ttk.Label(face_frame, text=label.replace("_", " ").title()).grid(row=row, column=0, sticky="w", padx=4)
            ttk.Entry(face_frame, textvariable=var, width=12).grid(row=row, column=1, padx=4, pady=2)
            row += 1

        ttk.Button(face_frame, text="Generate Face", command=self._generate_face).grid(row=row, column=0, columnspan=2, pady=8)

        # Right: Pocket controls
        pocket_frame = ttk.LabelFrame(frame, text="Rectangular Pocket")
        pocket_frame.grid(row=0, column=1, padx=10, pady=10, sticky="nsew")

        self.pocket_vars = {
            "width": tk.DoubleVar(value=50.0),
            "length": tk.DoubleVar(value=40.0),
            "depth": tk.DoubleVar(value=4.0),
            "tool_dia": tk.DoubleVar(value=6.0),
            "rpm": tk.IntVar(value=2200),
            "feed": tk.DoubleVar(value=280.0),
            "z_step": tk.DoubleVar(value=1.0),
        }

        row = 0
        for label, var in self.pocket_vars.items():
            ttk.Label(pocket_frame, text=label.replace("_", " ").title()).grid(row=row, column=0, sticky="w", padx=4)
            ttk.Entry(pocket_frame, textvariable=var, width=12).grid(row=row, column=1, padx=4, pady=2)
            row += 1

        ttk.Button(pocket_frame, text="Generate Pocket", command=self._generate_pocket).grid(row=row, column=0, columnspan=2, pady=8)

        # Generated code viewer
        code_frame = ttk.LabelFrame(frame, text="Generated G-code (last job)")
        code_frame.grid(row=1, column=0, columnspan=2, padx=10, pady=10, sticky="nsew")

        self.code_text = scrolledtext.ScrolledText(code_frame, height=22, width=100, font=("Courier", 10))
        self.code_text.pack(fill="both", expand=True, padx=6, pady=6)

        ttk.Button(code_frame, text="Save .nc File", command=self._save_nc).pack(side="left", padx=6)
        ttk.Button(code_frame, text="Copy to Clipboard", command=self._copy_code).pack(side="left", padx=6)

        # === Job Assistant ===
        planner_frame = ttk.LabelFrame(frame, text="Job Assistant")
        planner_frame.grid(row=2, column=0, columnspan=2, padx=10, pady=10, sticky="ew")

        self.plan_desc = tk.StringVar(value="face the top of this 120x90 stock then pocket a 50x40 recess 3mm deep in the center")
        ttk.Entry(planner_frame, textvariable=self.plan_desc, width=80).pack(side="left", padx=6, fill="x", expand=True)
        ttk.Button(planner_frame, text="Plan & Generate", command=self._plan_job).pack(side="left", padx=6)

        ttk.Label(planner_frame, text="Enter a description of the work. The planner will generate a suitable sequence of operations.").pack(pady=4)

        frame.columnconfigure(0, weight=1)
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(1, weight=1)

    def _build_preview_tab(self):
        frame = ttk.Frame(self.notebook)
        self.notebook.add(frame, text="Preview + Memory")

        info = tk.Text(frame, height=6, wrap="word")
        info.insert("1.0", 
            "LIVE PREVIEW COMING SOON (matplotlib embedded view)\n\n"
            "For now this tab shows memory impact estimates and compact (drip-optimized) version of the last generated program.\n"
            "This is the heart of the 'TurboQuant' memory bypass strategy for the 0-Mate M."
        )
        info.pack(fill="x", padx=10, pady=10)

        self.memory_label = ttk.Label(frame, text="Generate a job on the Operations tab to see memory estimate.", font=("Helvetica", 12, "bold"))
        self.memory_label.pack(pady=10)

        ttk.Button(frame, text="Show Compact (Drip) Version of Last Job", 
                   command=self._show_compact).pack(pady=6)

        self.compact_text = scrolledtext.ScrolledText(frame, height=18, font=("Courier", 9))
        self.compact_text.pack(fill="both", expand=True, padx=10, pady=6)

    def _build_dnc_tab(self):
        frame = ttk.Frame(self.notebook)
        self.notebook.add(frame, text="Turbo Drip Feed (Memory Bypass)")

        ttk.Label(frame, text="TURBO DRIP FEED — The solution to 0-Mate M memory limits", font=("Helvetica", 14, "bold")).pack(pady=10)

        cfg_frame = ttk.LabelFrame(frame, text="Serial Settings (0-Mate M typical)")
        cfg_frame.pack(padx=10, pady=6, fill="x")

        self.dnc_baud = tk.IntVar(value=4800)
        self.dnc_turbo = tk.BooleanVar(value=True)
        self.dnc_port = tk.StringVar(value="")

        # Port selection - cross platform (COMx on Windows, /dev/tty on macOS/Linux)
        ttk.Label(cfg_frame, text="Serial Port:").grid(row=0, column=0, sticky="w", padx=4)
        self.port_combo = ttk.Combobox(cfg_frame, textvariable=self.dnc_port, width=28, state="readonly")
        self.port_combo.grid(row=0, column=1, padx=4)

        ttk.Button(cfg_frame, text="Refresh Ports", command=self._refresh_ports).grid(row=0, column=2, padx=6)

        ttk.Label(cfg_frame, text="Baud:").grid(row=0, column=3, sticky="w", padx=10)
        ttk.Entry(cfg_frame, textvariable=self.dnc_baud, width=8).grid(row=0, column=4)

        ttk.Checkbutton(cfg_frame, text="Turbo Mode (max speed)", variable=self.dnc_turbo).grid(row=0, column=5, padx=15)

        # Initial port population
        self._refresh_ports()

        btn_frame = ttk.Frame(frame)
        btn_frame.pack(pady=8)

        ttk.Button(btn_frame, text="Connect / Test", command=self._dnc_connect).pack(side="left", padx=6)
        ttk.Button(btn_frame, text="SEND LAST JOB VIA TURBO DRIP", command=self._dnc_send).pack(side="left", padx=6)
        ttk.Button(btn_frame, text="STOP", command=self._dnc_stop).pack(side="left", padx=6)

        self.dnc_log = scrolledtext.ScrolledText(frame, height=18, bg="black", fg="#00ff00", font=("Courier", 10))
        self.dnc_log.pack(fill="both", expand=True, padx=10, pady=6)

        ttk.Label(frame, text="Tip: On Windows, open Device Manager > Ports (COM & LPT) to find your USB-Serial adapter (usually COM3-COM10). Put the machine in TAPE or DNC mode before sending.", 
                  foreground="red").pack(pady=4)

        self.dnc_sender = None

    def _refresh_ports(self):
        """Populate the port combobox with real available serial ports (cross-platform)."""
        try:
            from ..dnc.drip_sender import list_serial_ports
            ports = list_serial_ports()
            if ports:
                self.port_combo["values"] = ports
                # Prefer a reasonable default
                current = self.dnc_port.get()
                if current in ports:
                    self.port_combo.set(current)
                else:
                    self.port_combo.set(ports[0])
            else:
                # Fallback suggestions
                if self._is_windows():
                    fallback = ["COM3", "COM4", "COM5", "COM6"]
                else:
                    fallback = ["/dev/tty.usbserial-110", "/dev/ttyUSB0"]
                self.port_combo["values"] = fallback
                self.port_combo.set(fallback[0])
                self._dnc_log("No serial ports detected automatically. Plug in your USB-RS232 adapter and click Refresh.")
        except Exception as e:
            self.port_combo["values"] = ["COM3", "COM4"] if self._is_windows() else ["/dev/tty.usbserial-110"]
            self.port_combo.set(self.port_combo["values"][0])
            self._dnc_log(f"Port refresh error: {e}")

    def _is_windows(self):
        import platform
        return platform.system() == "Windows"

    # --- Action handlers ---

    def _generate_face(self):
        try:
            op = FaceOp(**{k: v.get() for k, v in self.face_vars.items()})
            self.current_lines = op.generate_lines()
            self._display_code(self.current_lines)
            self._update_memory_estimate()
            self.status.set("Face job generated. Ready for Turbo Drip or save.")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def _generate_pocket(self):
        try:
            op = PocketOp(**{k: v.get() for k, v in self.pocket_vars.items()})
            self.current_lines = op.generate_lines()
            self._display_code(self.current_lines)
            self._update_memory_estimate()
            self.status.set("Pocket job generated. Ready for Turbo Drip or save.")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def _display_code(self, lines):
        self.code_text.delete("1.0", "end")
        self.code_text.insert("1.0", "\n".join(lines))

    def _update_memory_estimate(self):
        if not self.current_lines:
            return
        est = estimate_memory_impact(self.current_lines)
        msg = (f"~{est['full_approx_kb']} KB  |  {est['full_blocks']} blocks  |  "
               f"Compact ~{est['compact_approx_kb']} KB")
        if est["recommend_drip_feed"]:
            msg += "   >>> USE TURBO DRIP FEED <<<"
        self.memory_label.config(text=msg)

    def _show_compact(self):
        if not self.current_lines:
            messagebox.showinfo("Nothing generated", "Generate a job first on the Operations tab.")
            return
        compact = compact_for_drip(self.current_lines, aggressive=True)
        self.current_compact_lines = compact
        self.compact_text.delete("1.0", "end")
        self.compact_text.insert("1.0", "\n".join(compact[:80]) + "\n... (truncated for display)")
        self.status.set("Compact drip-optimized version shown. This is what gets sent in Turbo mode.")

    def _save_nc(self):
        if not self.current_lines:
            return
        path = filedialog.asksaveasfilename(defaultextension=".nc", filetypes=[("G-code", "*.nc *.gcode *.tap"), ("All files", "*.*")])
        if path:
            with open(path, "w") as f:
                f.write("\n".join(self.current_lines) + "\n")
            self.status.set(f"Saved: {path}")

    def _copy_code(self):
        if self.current_lines:
            self.root.clipboard_clear()
            self.root.clipboard_append("\n".join(self.current_lines))
            self.status.set("Code copied to clipboard.")

    def _plan_job(self):
        """High-level job planner entry point."""
        planner = JobPlanner()
        stock = {"width": 120.0, "length": 90.0, "depth": 4.0}
        try:
            ops = planner.plan(self.plan_desc.get(), stock)
            if ops:
                first_op = ops[0]
                self.current_lines = first_op.generate_lines()
                self._display_code(self.current_lines)
                self._update_memory_estimate()
                summary = planner.to_summary(ops)
                mem_note = planner.estimate_memory(ops)
                self.status.set(f"Planned: {summary} | {mem_note}")
                if hasattr(self, "monitor") and self.monitor:
                    state = self.monitor.get_control_state().get_state()
                    self._dnc_log(f"Control state: {state}")
            else:
                self.status.set("Planner could not create operations from description.")
        except Exception as e:
            messagebox.showerror("Planner Error", str(e))

    # --- DNC actions ---

    def _dnc_log(self, msg: str):
        self.dnc_log.insert("end", msg + "\n")
        self.dnc_log.see("end")
        self.root.update_idletasks()

    def _dnc_connect(self):
        port = self.dnc_port.get().strip()
        if not port:
            messagebox.showwarning("Port", "Please select a serial port from the list (click Refresh Ports). On Windows this will be something like COM4.")
            return

        try:
            cfg = DripConfig(
                port=port,
                baudrate=self.dnc_baud.get(),
                turbo=self.dnc_turbo.get(),
            )
            self.dnc_sender = create_mycenter_drip_sender(port, turbo=self.dnc_turbo.get())
            self.dnc_sender.config = cfg
            self.dnc_sender.config.log = self._dnc_log

            # Create industrial monitor with notifications
            self.monitor = create_monitor(self.dnc_sender)

            if self.dnc_sender.connect():
                self._dnc_log("✓ Connected successfully. Monitoring enabled.")
                # Optionally auto-backup parameters (industrial best practice)
                if config.auto_backup_params:
                    self._dnc_log("Auto parameter backup initiated (feature stub - extend for full O-Mate protocol).")
            else:
                self._dnc_log("✗ Failed to open port. Check USB adapter drivers, cable, and that the port is not in use by another program.")
        except Exception as e:
            self._dnc_log(f"Connection error: {e}")

    def _dnc_send(self):
        if not self.current_lines:
            messagebox.showinfo("No program", "Generate a job first.")
            return
        if not self.dnc_sender:
            self._dnc_connect()
            if not self.dnc_sender:
                return

        program_name = f"Job_{datetime.datetime.now().strftime('%H%M%S')}"
        total_blocks = len(self.current_lines)

        # Enable monitoring + phone notifications (industrial feature)
        if hasattr(self, 'monitor') and self.monitor:
            self.monitor.start_job(
                program_name=program_name,
                total_blocks=total_blocks,
                lines=self.current_lines
            )
            self._dnc_log("=== Monitoring active with phone notifications (if configured) ===")
            # The monitor drives the actual send with callbacks
            # For demo we still call send directly; in production the monitor thread handles it
        else:
            self._dnc_log("Monitoring not initialized - falling back to basic send.")

        use_compact = True
        self._dnc_log("=== Starting Turbo Drip Send ===")
        success = self.dnc_sender.send_lines(
            self.current_lines,
            compact=use_compact,
            progress_cb=lambda sent, total, status: self._dnc_log(status)
        )
        if success:
            self._dnc_log("=== Send completed successfully ===")
            if hasattr(self, 'monitor') and self.monitor:
                self.monitor.current_job.update(status="completed") if self.monitor.current_job else None
        else:
            self._dnc_log("Send failed or was stopped.")
            if hasattr(self, 'monitor') and self.monitor:
                self.monitor._handle_error("Send aborted or failed.") if hasattr(self.monitor, '_handle_error') else None

    def _dnc_stop(self):
        if self.dnc_sender:
            self.dnc_sender.stop()


def launch_gui():
    root = tk.Tk()
    app = JamiesAppGUI(root)
    root.mainloop()


if __name__ == "__main__":
    launch_gui()
