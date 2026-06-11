"""
Parametric operations for the Mycenter-0.

All dimensions in mm.
All operations produce safe, multi-pass, well-commented G-code.
"""

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from .machine import MACHINE, validate_position, get_safe_z_for_atc, get_pre_tool_change_block
from .postprocessor import make_header, make_footer, make_startup, compact_for_drip


@dataclass
class Operation:
    """Base class for all operations."""
    # Subclasses must define their own fields.
    # We avoid defaulted fields here to prevent dataclass inheritance ordering issues.

    def generate_lines(self) -> List[str]:
        raise NotImplementedError

    def get_preview_data(self) -> dict:
        """Return data useful for 2D/2.5D preview (stock, paths, etc.)."""
        return {}

    @property
    def name(self) -> str:
        return self.__class__.__name__.replace("Op", "").lower()


@dataclass
class FaceOp(Operation):
    """Zig-zag facing operation with multiple Z levels and full edge coverage."""

    width: float
    length: float
    depth: float
    tool_dia: float
    rpm: int
    feed: float
    z_step: float = 0.6
    stepover: Optional[float] = None
    clearance: float = 5.0
    program: int = 1000
    tool: int = 1

    name: str = "face"

    def __post_init__(self):
        if self.stepover is None:
            self.stepover = self.tool_dia * 0.65

    def generate_lines(self) -> List[str]:
        if self.depth <= 0 or self.width <= 0 or self.length <= 0 or self.tool_dia <= 0:
            raise ValueError("All dimensions and tool diameter must be positive")
        if self.rpm <= 0 or self.feed <= 0:
            raise ValueError("RPM and feed must be positive")

        # Envelope check at extremes (full coverage paths)
        _validate_envelope(-self.tool_dia/2, 0, -self.depth, "face start")
        _validate_envelope(self.width + self.tool_dia/2, self.length, -self.depth, "face end")

        header = make_header(
            self.program,
            f"FACE {self.width:.1f}x{self.length:.1f} DP{self.depth:.2f} | DIA{self.tool_dia:.1f}",
        )
        lines = header[:]
        lines += make_startup(self.tool, self.tool_dia, self.rpm, self.clearance)

        r = self.tool_dia / 2.0
        step = self.stepover or (self.tool_dia * 0.65)

        z_levels = _compute_z_levels(self.depth, self.z_step)

        # Tool center extents for full coverage
        x_min = 0.0 - r
        x_max = self.width + r
        y_first = r
        y_last = self.length - r

        y_pos = _compute_positions(y_first, y_last, step)
        if not y_pos:
            y_pos = [0.0]

        plunge_f = max(25.0, self.feed * 0.30)

        lines.append(f"( RECT STOCK TO FACE: {self.width:.2f} x {self.length:.2f} mm )")
        lines.append(f"( DEPTH: {self.depth:.3f}  Z-STEP: {self.z_step:.3f}  STEPOVER: {step:.3f} )")
        lines.append(f"( Z LEVELS: {len(z_levels)}   Y PASSES/LEVEL: {len(y_pos)} )")
        lines.append("")

        for iz, z in enumerate(z_levels):
            lines.append(f"( --- Z LEVEL {iz+1}/{len(z_levels)}  Z={z:.3f} --- )")
            if iz > 0:
                lines.append(f"G00 Z{self.clearance:.3f}  (RETRACT)")

            first_y = y_pos[0]
            lines.append(f"G00 X{x_min:.3f} Y{first_y:.3f}  (START)")
            lines.append(f"G01 Z{z:.3f} F{plunge_f:.0f}  (PLUNGE)")

            for i, y in enumerate(y_pos):
                x_to = x_max if (i % 2 == 0) else x_min
                lines.append(f"G01 X{x_to:.3f} Y{y:.3f} F{self.feed:.0f}  (FACE)")
                if i < len(y_pos) - 1:
                    ny = y_pos[i + 1]
                    lines.append(f"G01 Y{ny:.3f} F{self.feed:.0f}  (STEPOVER)")

        lines += make_footer()
        return lines

    def get_preview_data(self) -> dict:
        r = self.tool_dia / 2.0
        return {
            "type": "face",
            "stock": {"x": self.width, "y": self.length, "z_top": 0.0, "z_bottom": -self.depth},
            "tool_dia": self.tool_dia,
            "paths": "zigzag",  # placeholder for GUI
        }


@dataclass
class PocketOp(Operation):
    """Rectangular pocket: center plunge + raster + perimeter finish at each level."""

    width: float
    length: float
    depth: float
    tool_dia: float
    rpm: int
    feed: float
    z_step: float = 1.0
    stepover: Optional[float] = None
    clearance: float = 5.0
    program: int = 1001
    tool: int = 1

    name: str = "pocket"

    def __post_init__(self):
        if self.stepover is None:
            self.stepover = self.tool_dia * 0.48

    def generate_lines(self) -> List[str]:
        if self.depth <= 0 or self.width <= 0 or self.length <= 0 or self.tool_dia <= 0:
            raise ValueError("Dimensions and tool dia must be > 0")

        # Validate key pocket positions against envelope
        r = self.tool_dia / 2
        _validate_envelope(r, r, -self.depth, "pocket inner corner")
        _validate_envelope(self.width - r, self.length - r, -self.depth, "pocket far corner")

        header = make_header(
            self.program,
            f"POCKET {self.width:.1f}x{self.length:.1f} DP{self.depth:.2f} | DIA{self.tool_dia:.1f}",
        )
        lines = header[:]
        lines += make_startup(self.tool, self.tool_dia, self.rpm, self.clearance)

        r = self.tool_dia / 2.0
        step = self.stepover or (self.tool_dia * 0.48)

        z_levels = _compute_z_levels(self.depth, self.z_step)

        ix_min = r
        ix_max = self.width - r
        iy_min = r
        iy_max = self.length - r

        if ix_max <= ix_min or iy_max <= iy_min:
            # Still generate — will be a thin slot or warning in UI
            pass

        y_pos = _compute_positions(iy_min, iy_max, step)
        if not y_pos:
            y_pos = [(iy_min + iy_max) / 2.0]

        cx, cy = self.width / 2.0, self.length / 2.0
        plunge_f = max(25.0, self.feed * 0.28)

        lines.append(f"( RECT POCKET: {self.width:.2f} x {self.length:.2f} mm )")
        lines.append(f"( DEPTH: {self.depth:.3f}  Z-STEP: {self.z_step:.3f}  STEPOVER: {step:.3f} )")
        lines.append(f"( Z LEVELS: {len(z_levels)} )")
        lines.append("")

        for iz, z in enumerate(z_levels):
            lines.append(f"( --- Z LEVEL {iz+1}/{len(z_levels)}  Z={z:.3f} --- )")
            lines.append(f"G00 Z{self.clearance:.3f}")
            lines.append(f"G00 X{cx:.3f} Y{cy:.3f}  (CENTER PLUNGE)")
            lines.append(f"G01 Z{z:.3f} F{plunge_f:.0f}  (PLUNGE)")

            # Raster start
            first_y = y_pos[0]
            lines.append(f"G01 X{ix_min:.3f} Y{first_y:.3f} F{self.feed:.0f}")

            for i, y in enumerate(y_pos):
                x_to = ix_max if (i % 2 == 0) else ix_min
                lines.append(f"G01 X{x_to:.3f} Y{y:.3f} F{self.feed:.0f}  (RASTER)")
                if i < len(y_pos) - 1:
                    lines.append(f"G01 Y{y_pos[i+1]:.3f} F{self.feed:.0f}  (STEPOVER)")

            # Perimeter finish
            lines.append(f"G01 X{ix_min:.3f} Y{iy_min:.3f} F{self.feed:.0f}  (CONTOUR)")
            lines.append(f"G01 X{ix_max:.3f} Y{iy_min:.3f} F{self.feed:.0f}")
            lines.append(f"G01 X{ix_max:.3f} Y{iy_max:.3f} F{self.feed:.0f}")
            lines.append(f"G01 X{ix_min:.3f} Y{iy_max:.3f} F{self.feed:.0f}")
            lines.append(f"G01 X{ix_min:.3f} Y{iy_min:.3f} F{self.feed:.0f}  (CLOSE)")

        lines += make_footer()
        return lines

    def get_preview_data(self) -> dict:
        return {
            "type": "pocket",
            "stock": {"x": self.width, "y": self.length, "z_top": 0.0, "z_bottom": -self.depth},
            "tool_dia": self.tool_dia,
        }


# --- Helpers (same logic as original, cleaned) ---

def _compute_z_levels(total_depth: float, z_step: float) -> List[float]:
    if total_depth <= 0:
        return [0.0]
    levels: List[float] = []
    current = -min(z_step, total_depth)
    while True:
        levels.append(round(current, 4))
        if current <= -total_depth + 1e-6:
            break
        current = max(current - z_step, -total_depth)
    return levels


def _compute_positions(start: float, end: float, step: float) -> List[float]:
    if start > end + 1e-6:
        return [start]
    pos: List[float] = []
    p = start
    while p <= end + 1e-6:
        pos.append(round(p, 4))
        p += step
    if pos and pos[-1] < end - 1e-6:
        pos.append(round(end, 4))
    return pos


def _validate_envelope(x: float, y: float, z: float, context: str = "") -> None:
    """Raise if position exceeds known machine envelope (prevents overtravel alarms 500+)."""
    if not validate_position(x, y, z):
        raise ValueError(
            f"Position X{x:.1f} Y{y:.1f} Z{z:.1f} outside machine envelope. "
            f"Revise stock/operation size. {context}"
        )


def generate_compact_version(op: Operation) -> List[str]:
    """Convenience: full readable lines -> compact drip version."""
    full = op.generate_lines()
    return compact_for_drip(full, aggressive=True)


# --- Additional operations from field experience (drilling patterns common on small VMC) ---

@dataclass
class SimpleDrillOp(Operation):
    """Peck or plunge drilling. Linear moves for maximum 0-Mate M compatibility."""

    x: float
    y: float
    depth: float
    tool_dia: float
    rpm: int
    feed: float
    peck: float = 0.0  # 0 = single plunge
    clearance: float = 5.0
    program: int = 1002
    tool: int = 1

    def generate_lines(self) -> List[str]:
        if self.depth <= 0 or self.tool_dia <= 0 or self.rpm <= 0 or self.feed <= 0:
            raise ValueError("depth, tool_dia, rpm, feed > 0 required")
        _validate_envelope(self.x, self.y, -self.depth, "drill location")

        header = make_header(self.program, f"DRILL X{self.x:.1f}Y{self.y:.1f} DP{self.depth:.1f}")
        lines = header[:]
        lines += make_startup(self.tool, self.tool_dia, self.rpm, self.clearance)

        lines.append(f"G00 X{self.x:.3f} Y{self.y:.3f} Z{self.clearance:.3f}")
        if self.peck > 0:
            current = 0.0
            while current > -self.depth + 0.01:
                current = max(current - self.peck, -self.depth)
                lines.append(f"G01 Z{current:.3f} F{self.feed:.0f}")
                if current > -self.depth + 0.01:
                    lines.append(f"G00 Z{self.clearance:.3f}")
                    lines.append(f"G00 Z{current + 1.0:.3f}")  # chip break retract
        else:
            lines.append(f"G01 Z{-self.depth:.3f} F{self.feed:.0f}")
        lines.append(f"G00 Z{self.clearance:.3f}")
        lines += make_footer()
        return lines


@dataclass
class BoltCircleOp(Operation):
    """Bolt circle using linear positioning (no arcs for broadest compatibility)."""

    cx: float  # center X
    cy: float  # center Y
    radius: float
    holes: int
    depth: float
    tool_dia: float
    rpm: int
    feed: float
    clearance: float = 5.0
    program: int = 1003
    tool: int = 1

    def generate_lines(self) -> List[str]:
        import math
        if self.holes < 3 or self.radius <= 0 or self.depth <= 0:
            raise ValueError("holes >=3, radius>0, depth>0 required")

        header = make_header(self.program, f"BOLTCIRCLE R{self.radius:.1f}x{self.holes} DP{self.depth:.1f}")
        lines = header[:]
        lines += make_startup(self.tool, self.tool_dia, self.rpm, self.clearance)

        step = 360.0 / self.holes
        for i in range(self.holes):
            ang = math.radians(i * step)
            x = self.cx + self.radius * math.cos(ang)
            y = self.cy + self.radius * math.sin(ang)
            _validate_envelope(x, y, -self.depth, f"hole {i+1}")

            lines.append(f"G00 X{x:.3f} Y{y:.3f} Z{self.clearance:.3f}")
            lines.append(f"G01 Z{-self.depth:.3f} F{self.feed:.0f}")
            lines.append(f"G00 Z{self.clearance:.3f}")

        lines += make_footer()
        return lines
