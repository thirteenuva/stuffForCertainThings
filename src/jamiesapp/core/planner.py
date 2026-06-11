"""
High-level job planner for the Mycenter-0.

Accepts a plain-language description of the desired work and produces
a sequence of operations that respects the machine's physical limits
and the control's memory constraints.
"""

from typing import List, Dict, Any
import json
from pathlib import Path
from .operations import FaceOp, PocketOp
from .machine import MACHINE


class JobPlanner:
    """
    Simple but useful planner.
    Takes a high-level task description and produces a list of Operation objects.
    Respects machine limits and tries to stay memory-friendly (prefers larger steps when possible).
    Uses conservative feeds from tool data when available.
    """

    def __init__(self):
        self.machine = MACHINE
        self.tools = self._load_tools()

    def _load_tools(self) -> List[Dict]:
        try:
            path = Path(__file__).parent.parent / "data" / "tools.json"
            with open(path) as f:
                return json.load(f)
        except Exception:
            return []  # graceful fallback

    def _conservative_feed(self, tool_dia: float, material: str = "aluminum") -> float:
        """Return conservative feed from tool data or safe default."""
        for t in self.tools:
            if abs(t.get("dia_mm", 0) - tool_dia) < 0.5:
                sfm = t.get(f"recommended_sfm_{material}", 100)
                # Very rough: feed ≈ (sfm * 3.82 / dia) * chip_load * flutes (simplified)
                return max(150.0, (sfm * 3.82 / tool_dia) * 0.05 * 4)
        return 250.0  # safe default for this machine power level

    def plan(self, description: str, stock: Dict[str, float], tool_dia: float = 10.0,
             rpm: int = 2000, feed: float = 300.0) -> List[Any]:
        """
        Very lightweight NLP-ish planner.
        Looks for keywords and builds a sensible sequence.

        Example descriptions:
        - "face the top then pocket a 40x30 hole 3mm deep in the center"
        - "just face this 100x80 plate 1.5 deep"
        """
        desc = description.lower()
        ops = []
        width = stock.get("width", 100.0)
        length = stock.get("length", 80.0)
        depth = stock.get("depth", 2.0)

        # Always start with facing if "face" mentioned or it's the main surface
        if "face" in desc or "top" in desc or not any(k in desc for k in ["pocket", "drill", "hole"]):
            face_depth = min(1.5, depth) if "deep" not in desc else min(depth, 1.5)
            safe_feed = self._conservative_feed(tool_dia)
            ops.append(FaceOp(
                width=width, length=length, depth=face_depth,
                tool_dia=tool_dia, rpm=rpm, feed=safe_feed,
                z_step=0.8,  # slightly aggressive for speed on small machine
            ))

        # Detect pocket
        if "pocket" in desc or "hole" in desc or "recess" in desc:
            p_width = width * 0.6
            p_length = length * 0.5
            p_depth = depth - 0.5 if depth > 1 else depth

            # crude center pocket
            safe_feed = self._conservative_feed(max(6.0, tool_dia * 0.7))
            ops.append(PocketOp(
                width=p_width, length=p_length, depth=p_depth,
                tool_dia=max(6.0, tool_dia * 0.7), rpm=rpm + 200, feed=safe_feed,
                z_step=1.0,
            ))

        # If nothing matched, default to a safe face
        if not ops:
            ops.append(FaceOp(
                width=width, length=length, depth=min(depth, 1.0),
                tool_dia=tool_dia, rpm=rpm, feed=feed
            ))

        return ops

    def estimate_memory(self, ops: List[Any]) -> str:
        """Rough futuristic estimate using the machine's known limits."""
        total_blocks = 0
        for op in ops:
            lines = op.generate_lines()
            total_blocks += len(lines)
        # Use the conservative threshold from machine model
        threshold = getattr(self.machine, 'recommend_drip_above_blocks', 800)
        if total_blocks > threshold:
            return f"High memory use ({total_blocks} blocks). Strongly recommended to use Turbo Drip."
        return f"Reasonable size ({total_blocks} blocks). Drip or load should be fine."

    def to_summary(self, ops: List[Any]) -> str:
        return "\n".join([f"- {type(op).__name__}: {op.width:.0f}x{op.length:.0f} x {op.depth:.1f}mm" for op in ops])
