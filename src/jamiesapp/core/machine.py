"""
Machine model for Kitamura Mycenter-0 (Mycenter Zero) + FANUC Series 0-Mate M.

Values compiled from machine specs, control manuals, and common field experience
with these vintage controls (parameter loss, ATC macro fragility, DNC quirks,
overtravel during moves/homing, conservative power limits on 5-7.5 HP BT-30).

**IMPORTANT**: Verify ALL values on your specific machine. Parameters, macro
presence, and exact travels can vary. Always backup parameters, offsets,
programs, and macros via DNC before making changes.
"""

from dataclasses import dataclass
from typing import Tuple, Dict


@dataclass
class MachineLimits:
    """Physical and control limits, plus experience-based notes."""

    name: str = "Kitamura Mycenter-0 (Mycenter Zero)"
    control: str = "FANUC Series 0-Mate M"

    # Travels (mm) — typical; verify with G53 or manual measurement
    x_travel: float = 305.0
    y_travel: float = 255.0
    z_travel: float = 260.0

    # Spindle
    min_rpm: int = 80
    max_rpm: int = 8000

    # Rapids (mm/min)
    rapid_xy: float = 40000.0
    rapid_z: float = 36000.0

    # Safe heights (mm)
    default_clearance: float = 5.0
    full_retract_z: float = 50.0
    # Minimum Z for safe ATC (tool change) — from field experience, go high
    # to clear fixtures and allow arm swing. Add extra margin.
    safe_z_for_tool_change: float = 80.0

    # Memory / program limits (experience: keep programs small or use drip)
    recommend_drip_above_blocks: int = 800
    # Rough "tape meter" equivalent; actual capacity varies with options
    max_reasonable_blocks_for_load: int = 1500

    # ATC notes (critical — many units use custom macros O9000+)
    atc_stations: int = 16
    max_tool_dia: float = 50.0  # mm typical
    max_tool_length: float = 200.0  # mm from gauge line, verify
    # Common issue: macros lost on parameter restore. App should support backup.
    atc_uses_macro: bool = True
    # Recommended: always retract to safe_z_for_tool_change before Txx M06

    # Table / workholding
    max_table_load_kg: float = 60.0  # conservative

    # Common DNC / comms from experience with 0-Mate M
    # Start here; adjust per your parameters (0552 for baud, etc.)
    recommended_baud: int = 4800
    recommended_parity: str = "E"
    recommended_stopbits: int = 2
    recommended_databits: int = 7
    # Use XON/XOFF; hardware flow can be flaky on old cables
    use_xonxoff: bool = True

    # Safety / common alarms to avoid
    # Overtravel (500-507 series) during moves or homing — enforce envelope
    # ATC alarms during tool change — proper Z retract + spindle stop critical
    # Macro not found after param loss — backup O9xxx programs


@dataclass
class SafetyDefaults:
    """Standard safety elements. Every program must start with these."""

    safety_block: str = "G40 G49 G80 G90 G54 G21 G17"
    plane: str = "G17"
    units: str = "G21"
    work_offset: str = "G54"

    spindle_dwell_sec: float = 2.0
    tool_change_dwell_sec: float = 2.0

    # Always insert this before any tool change (Txx M06) to prevent crashes
    # and give ATC room. Experience shows Z80+ is safer on these small machines.
    pre_tool_change_retract: str = "G00 Z80.0  (SAFE RETRACT FOR ATC - VERIFY ON YOUR MACHINE)"


MACHINE = MachineLimits()
SAFETY = SafetyDefaults()


def get_machine_envelope() -> Tuple[float, float, float]:
    """Return (X, Y, Z) max travels in mm. Use for validation in generators."""
    return MACHINE.x_travel, MACHINE.y_travel, MACHINE.z_travel


def format_safety_block() -> str:
    return SAFETY.safety_block


def get_full_retract() -> float:
    return MACHINE.full_retract_z


def get_safe_z_for_atc() -> float:
    """Z height that must be reached before any tool change command."""
    return MACHINE.safe_z_for_tool_change


def get_pre_tool_change_block() -> str:
    """Block to insert before Txx M06. Critical for this machine's ATC."""
    return SAFETY.pre_tool_change_retract


def get_dnc_defaults() -> Dict[str, any]:
    """Recommended starting RS-232 settings based on common 0-Mate M setups."""
    return {
        "baud": MACHINE.recommended_baud,
        "parity": MACHINE.recommended_parity,
        "stopbits": MACHINE.recommended_stopbits,
        "databits": MACHINE.recommended_databits,
        "xonxoff": MACHINE.use_xonxoff,
    }


def validate_position(x: float, y: float, z: float) -> bool:
    """Return False if position is outside known envelope (prevents overtravel)."""
    x_max, y_max, z_max = get_machine_envelope()
    return (0 <= x <= x_max and
            0 <= y <= y_max and
            -z_max <= z <= MACHINE.default_clearance)  # allow some positive for safety
