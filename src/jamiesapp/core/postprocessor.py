"""
Post-processor for Mycenter-0 / 0-Mate M.

Responsible for:
- Standard headers / footers with safety block
- "Readable" vs "Drip-compact" (turbo minified) output
- Memory / size estimation
- Final assembly of program lines
"""

import datetime
from typing import List, Optional

from .machine import MACHINE, SAFETY, format_safety_block, get_full_retract


def make_header(program: int, description: str) -> List[str]:
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return [
        "%",
        f"O{program:04d}",
        "( KITAMURA MYCENTER-0  |  FANUC SERIES 0-MATE M )",
        f"( {description} )",
        f"( GENERATED: {ts}  |  JamiesApp )",
        "",
        "( --- SAFETY CANCEL BLOCK --- )",
        f"{format_safety_block()}   (COMP CANCEL / ABS / WORK OFFSET)",
        "",
    ]


def make_footer() -> List[str]:
    retract = get_full_retract()
    return [
        "",
        "( --- END OF PROGRAM --- )",
        f"G00 Z{retract:.1f}   (RETRACT TO SAFE HEIGHT)",
        "M05         (SPINDLE STOP)",
        "G49         (CANCEL TOOL LENGTH COMP)",
        "M30         (PROGRAM END & REWIND)",
        "%",
    ]


def make_startup(tool: int, tool_dia: float, rpm: int, clearance: float) -> List[str]:
    """Common startup after header (tool change, spindle, clearance, G43)."""
    lines = [
        f"T{tool} M06  (LOAD {tool_dia:.2f}mm DIA TOOL)",
        f"S{rpm} M03",
        f"G4 X{SAFETY.spindle_dwell_sec:.1f}   (SPINDLE DWELL / ACCELERATE)",
        f"G00 Z{clearance:.3f}  (CLEARANCE PLANE)",
        f"G43 H{tool} Z{clearance:.3f}  (TOOL LENGTH COMP)",
        "",
    ]
    return lines


def make_safe_tool_change(tool: int, tool_dia: float) -> List[str]:
    """Safe sequence before/around tool change. Critical for Mycenter-0 ATC.
    Experience: Always retract high, stop spindle, dwell. Insert this before
    any Txx M06 if changing tools mid-program.
    """
    from .machine import get_pre_tool_change_block, MACHINE
    lines = [
        get_pre_tool_change_block(),
        "M05  (SPINDLE STOP BEFORE ATC)",
        f"G4 X{MACHINE.tool_change_dwell_sec:.1f}",
        f"T{tool} M06  (LOAD {tool_dia:.2f}mm DIA TOOL)",
        f"S{rpm} M03  (SPINDLE ON AFTER CHANGE)",  # caller must provide rpm or adjust
        f"G4 X{SAFETY.spindle_dwell_sec:.1f}",
    ]
    return lines


def compact_for_drip(lines: List[str], aggressive: bool = True) -> List[str]:
    """
    Produce a memory-friendly / wire-efficient version for Turbo Drip Feed.

    - Strips most comments (keeps critical ones if not aggressive)
    - Removes unnecessary spaces
    - Removes blank lines
    - This is the "TurboQuant" step for G-code: send as little as possible.
    """
    out: List[str] = []
    for line in lines:
        l = line.strip()
        if not l:
            continue
        # Keep program start/end and safety
        if l.startswith("%") or l.startswith("O") or "G40 G49" in l:
            out.append(l)
            continue

        # Remove comments unless very important
        if "(" in l:
            if aggressive:
                # Strip everything after first (
                if l.startswith("("):
                    continue
                l = l.split("(", 1)[0].strip()
            else:
                # Keep some context comments
                pass

        # Collapse multiple spaces
        l = " ".join(l.split())

        if l:
            out.append(l)
    return out


def estimate_memory_impact(full_lines: List[str], compact_lines: Optional[List[str]] = None) -> dict:
    """
    Very rough estimator for 0-Mate M memory pressure.
    Real control uses internal representation, but this gives the user a warning.
    """
    full_chars = sum(len(l) + 1 for l in full_lines)  # +1 for newline
    compact_chars = sum(len(l) + 1 for l in (compact_lines or full_lines))

    # Very rough: assume ~4-6 bytes per character in control memory after compression
    # Plus overhead per block.
    full_blocks = len(full_lines)
    estimated_full_kb = max(1, int(full_chars * 0.6 / 1024))
    estimated_compact_kb = max(1, int(compact_chars * 0.55 / 1024))

    recommend_drip = full_blocks > MACHINE.recommend_drip_above_blocks or estimated_full_kb > 40

    return {
        "full_blocks": full_blocks,
        "full_approx_kb": estimated_full_kb,
        "compact_approx_kb": estimated_compact_kb,
        "recommend_drip_feed": recommend_drip,
        "warning": "Large job — use Turbo Drip Feed to bypass control memory limits." if recommend_drip else "",
    }


def assemble_program(
    program_num: int,
    description: str,
    body_lines: List[str],
    *,
    compact: bool = False,
) -> List[str]:
    """Full program assembly."""
    header = make_header(program_num, description)
    footer = make_footer()
    startup = []  # startup is usually included in the operation generators

    lines = header + body_lines + footer

    if compact:
        lines = compact_for_drip(lines, aggressive=True)

    return lines
