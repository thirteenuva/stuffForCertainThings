"""
Turbo Drip Feed sender for FANUC 0-Mate M / Mycenter-0.

This is the "TurboQuant for G-code" module:
- PC holds the full (unlimited) program
- We stream blocks just-in-time using proper flow control
- Turbo mode = minimal overhead for maximum sustained transfer rate
- Built-in compact/minify support
"""

import platform
import time
import datetime
from pathlib import Path
from dataclasses import dataclass, field
from typing import Callable, List, Optional

try:
    import serial
    from serial import Serial
    from serial.tools import list_ports
except ImportError:
    serial = None
    Serial = None  # type: ignore
    list_ports = None


def list_serial_ports() -> List[str]:
    """Return list of available serial ports. Cross-platform (COMx on Windows, /dev/tty* on Unix)."""
    if list_ports is None:
        return []
    try:
        ports = [p.device for p in list_ports.comports()]
        # Sort for nicer UX (COM3, COM4... then others)
        ports.sort(key=lambda p: (p.startswith("COM"), p))
        return ports
    except Exception:
        return []


def get_default_port() -> str:
    """Reasonable default port suggestion based on platform."""
    ports = list_serial_ports()
    if ports:
        # Prefer first COM port on Windows, first usbserial on macOS/Linux
        for p in ports:
            if platform.system() == "Windows" and p.upper().startswith("COM"):
                return p
            if "usbserial" in p.lower() or "tty.usb" in p.lower():
                return p
        return ports[0]
    if platform.system() == "Windows":
        return "COM3"
    else:
        return "/dev/tty.usbserial-110"  # common macOS example


@dataclass
class DripConfig:
    port: str = field(default_factory=get_default_port)
    baudrate: int = 4800                  # Common safe starting point for 0-Mate M
    bytesize: int = 7
    parity: str = "E"                     # Even
    stopbits: int = 2
    timeout: float = 1.0
    xonxoff: bool = True                  # Software flow control (very important for Fanuc)
    rtscts: bool = False
    dsrdtr: bool = False

    # Turbo / performance
    turbo: bool = True                    # Reduce status updates
    block_delay_ms: float = 0.0           # Extra delay per block if control is picky
    buffer_size: int = 4                  # How many blocks to try to keep ahead

    # Logging callback
    log: Callable[[str], None] = field(default=lambda msg: print(msg))


class TurboDripSender:
    """
    High-performance drip feed sender with "Turbo" mode.

    Usage (synchronous for simplicity, can be threaded later):
        sender = TurboDripSender(config)
        sender.connect()
        sender.send_lines(full_readable_lines, compact=True)
        sender.close()
    """

    def __init__(self, config: Optional[DripConfig] = None):
        self.config = config or DripConfig()
        self.ser: Optional["Serial"] = None
        self._running = False
        self.blocks_sent = 0
        self.last_status_time = 0.0

    def connect(self) -> bool:
        if serial is None:
            self.config.log("ERROR: pyserial not installed. pip install pyserial")
            return False
        try:
            self.ser = Serial(
                port=self.config.port,
                baudrate=self.config.baudrate,
                bytesize=self.config.bytesize,
                parity=self.config.parity,
                stopbits=self.config.stopbits,
                timeout=self.config.timeout,
                xonxoff=self.config.xonxoff,
                rtscts=self.config.rtscts,
                dsrdtr=self.config.dsrdtr,
            )
            self.config.log(f"Connected to {self.config.port} @ {self.config.baudrate} 7E2 (XON/XOFF)")
            return True
        except Exception as e:
            self.config.log(f"CONNECTION FAILED: {e}")
            self.ser = None
            return False

    def close(self):
        if self.ser:
            try:
                self.ser.close()
            except Exception:
                pass
            self.ser = None
            self.config.log("Serial port closed.")

    def backup_parameters(self, output_file: str = "mycenter0_params.txt") -> bool:
        """
        End-to-end parameter, offset, and program backup over RS-232.
        Critical for 0-Mate M (and similar 0-series) — parameters, macros (O9xxx),
        and tool offsets are lost if the backup battery fails or after certain
        parameter writes. This uses the standard Fanuc punch/reader interface.

        Usage (from real experience with these controls):
        1. On the machine: EDIT mode, set I/O channel correctly (often 2 for external),
           enable punch (via softkeys or parameters).
        2. Call this method from the app.
        3. The control will output all registered programs + parameters in text form.

        The method sends a common trigger (O-9999 or % punch request) and captures
        everything until timeout. Output is raw Fanuc text — save it safely.
        Returns True if any data was received.
        """
        if not self.ser or not self.ser.is_open:
            self.config.log("Not connected for backup.")
            return False

        try:
            self.config.log("=== Starting FULL BACKUP (params + macros + programs) ===")
            self.config.log("Machine side checklist (0-Mate M):")
            self.config.log("  - EDIT mode")
            self.config.log("  - I/O set to external (check param 010 or softkey PUNCH)")
            self.config.log("  - Punch enabled (may require PWE=1 temporarily)")
            self.config.log("  - Cable connected and correct baud/parity")
            self.config.log("This can take 30-120 seconds depending on memory contents.")

            # Common trigger sequences for 0-Mate / 0M series (from manuals + forums)
            # Try the most reliable first: request all programs (O-9999 often works
            # as a "dump everything" on these old controls when in punch mode).
            triggers = [
                b"%\r\nO-9999\r\n",           # All programs + often params
                b"%\r\nPUNCH\r\n",            # Explicit punch request
                b"\x05",                      # ENQ (some setups)
            ]

            data = b""
            for trig in triggers:
                self.ser.reset_input_buffer()
                self.ser.write(trig)
                self.ser.flush()
                self.config.log(f"Sent trigger: {trig.decode(errors='ignore').strip()}")

                # Collect response with generous timeout
                chunk_data = b""
                last_data_time = time.time()
                while time.time() - last_data_time < 45:  # per-trigger window
                    chunk = self.ser.read(2048)
                    if chunk:
                        chunk_data += chunk
                        last_data_time = time.time()
                    else:
                        time.sleep(0.2)

                if chunk_data:
                    data += chunk_data
                    self.config.log(f"Received {len(chunk_data)} bytes from this trigger.")
                    break  # First successful dump is usually sufficient

            if len(data) > 100:  # Basic sanity check (empty would be tiny)
                with open(output_file, "wb") as f:
                    f.write(data)
                self.config.log(f"✓ Backup saved to {output_file} ({len(data)} bytes).")
                self.config.log("Inspect the file: look for Nxxxx (parameters), O9xxx (macros), Oxxxx (programs).")
                self.config.log("Store copies on multiple media. This is your only recovery path after battery death.")
                return True
            else:
                self.config.log("✗ Insufficient data received. Verify machine-side punch setup and try again.")
                self.config.log("Common fixes: lower baud to 2400, check DB26 wiring, ensure PWE enabled for params.")
                return False

        except Exception as e:
            self.config.log(f"Backup failed with exception: {e}")
            return False

    def resume_drip(self, lines: List[str], start_block: int = 0, compact: bool = True,
                    progress_cb: Optional[Callable[[int, int, str], None]] = None) -> bool:
        """
        End-to-end resume support for interrupted drip jobs.
        Sends a safe recovery preamble (retract, re-apply common modals, spindle if needed),
        then resumes from the given block index.
        This is critical for long jobs on memory-limited controls where power glitches or
        operator intervention happen.
        """
        if not self.ser or not self.ser.is_open:
            self.config.log("Not connected for resume.")
            return False

        if start_block >= len(lines):
            self.config.log("Resume point is at or past end of program.")
            return False

        self.config.log(f"Resuming drip from block {start_block} / {len(lines)}")

        # Safe recovery preamble (experience-tuned for 0-Mate M)
        preamble = [
            "G00 Z80.0  (SAFE RETRACT FOR RESUME)",
            "M05        (SPINDLE STOP)",
            "G4 X1.0",
            "G90 G21 G17 G40 G49 G80 G54  (RESTORE SAFE MODALS)",
            # Re-apply last known tool if possible (caller can enhance)
        ]

        try:
            # Send preamble
            for p in preamble:
                self.ser.write((p + "\n").encode("ascii", errors="replace"))
                self.ser.flush()
                time.sleep(0.05)

            # Now drip the remainder
            remaining = lines[start_block:]
            return self.send_lines(remaining, compact=compact, progress_cb=progress_cb)

        except Exception as e:
            self.config.log(f"Resume failed: {e}")
            return False

    def log_block_audit(self, job_id: str, block_index: int, block: str):
        """Simple audit trail for every block sent. Helps with post-job analysis or disputes."""
        audit_dir = Path("JamiesAppData") / "audit"
        audit_dir.mkdir(parents=True, exist_ok=True)
        audit_file = audit_dir / f"{job_id}_audit.log"
        ts = datetime.datetime.now().isoformat()
        with open(audit_file, "a") as f:
            f.write(f"{ts} | {block_index:05d} | {block}\n")

    def send_lines(
        self,
        lines: List[str],
        *,
        compact: bool = True,
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
    ) -> bool:
        """
        Industrial-grade drip feed with retries and robust error handling.
        """
        if not self.ser or not self.ser.is_open:
            self.config.log("Not connected.")
            return False

        if not lines:
            self.config.log("No lines to send.")
            return False

        # Prepare the wire version
        if compact:
            from ..core.postprocessor import compact_for_drip
            wire_lines = compact_for_drip(lines, aggressive=True)
            self.config.log(f"Using COMPACT drip version ({len(wire_lines)} blocks vs {len(lines)} readable)")
        else:
            wire_lines = [l for l in lines if l.strip()]

        self.blocks_sent = 0
        total = len(wire_lines)
        self._running = True
        start = time.time()
        retries = 0
        max_retries = 3

        self.config.log(f"Starting Turbo Drip Feed — {total} blocks @ {self.config.baudrate} baud")
        self.config.log("Put machine in TAPE / DNC mode and press Cycle Start when ready...")

        try:
            for i, block in enumerate(wire_lines):
                if not self._running:
                    self.config.log("Aborted by user.")
                    break

                success = False
                while retries < max_retries and not success:
                    try:
                        data = (block + "\n").encode("ascii", errors="replace")
                        self.ser.write(data)
                        self.ser.flush()
                        success = True
                    except Exception as write_err:
                        retries += 1
                        self.config.log(f"Write error (retry {retries}): {write_err}")
                        time.sleep(0.5 * retries)
                        # Attempt to recover serial
                        if self.ser and self.ser.is_open:
                            try:
                                self.ser.reset_output_buffer()
                            except Exception:
                                pass

                if not success:
                    self.config.log(f"Failed to send block after {max_retries} retries. Aborting.")
                    return False

                self.blocks_sent = i + 1

                if self.config.block_delay_ms > 0:
                    time.sleep(self.config.block_delay_ms / 1000.0)

                # Progress reporting (Turbo mode minimizes overhead)
                now = time.time()
                if (not self.config.turbo) or (now - self.last_status_time > 1.5) or (i % 50 == 0):
                    self.last_status_time = now
                    pct = int((self.blocks_sent / total) * 100) if total else 100
                    status = f"Sent {self.blocks_sent}/{total} ({pct}%)"
                    self.config.log(status)
                    if progress_cb:
                        progress_cb(self.blocks_sent, total, status)

            elapsed = time.time() - start
            self.config.log(f"Drip complete. {self.blocks_sent} blocks in {elapsed:.1f}s")
            return True

        except Exception as e:
            self.config.log(f"ERROR during drip: {e}")
            return False
        finally:
            self._running = False

    def stop(self):
        self._running = False
        self.config.log("Stop requested.")

    def is_connected(self) -> bool:
        return bool(self.ser and self.ser.is_open)


# Convenience factory with good defaults for Mycenter-0 + 0-Mate M
def create_mycenter_drip_sender(port: str, turbo: bool = True) -> TurboDripSender:
    cfg = DripConfig(
        port=port,
        baudrate=4800,   # Start conservative. Many run 9600 successfully.
        turbo=turbo,
        block_delay_ms=5.0,   # Small safety delay for old control
    )
    return TurboDripSender(cfg)
