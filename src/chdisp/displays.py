"""Query and parse X11 display output state via xrandr.

xrandr is used rather than talking to the RandR X extension directly
(e.g. via python-xlib) because it already implements the CRTC/mode
allocation logic chdisp will eventually need for applying configurations,
not just reading them.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass

# Output name prefixes used by common built-in laptop panels.
_BUILTIN_PREFIXES = ("eDP", "LVDS", "DSI")

_HEADER_RE = re.compile(
    r"^(?P<name>\S+)\s+"
    r"(?P<status>connected|disconnected|unknown connection)"
    r"(?P<primary>\s+primary)?"
    r"(?:\s+(?P<w>\d+)x(?P<h>\d+)\+(?P<x>\d+)\+(?P<y>\d+))?"
)

# Indented mode lines, e.g. "   3840x2160     60.00*+  59.98    59.97".
# The '+' suffix on a rate marks that mode as the EDID-preferred one.
_MODE_RE = re.compile(r"^\s+(?P<w>\d+)x(?P<h>\d+)\s+(?P<rates>.*)$")


class XrandrError(RuntimeError):
    """Raised when xrandr cannot be run or fails."""


@dataclass(frozen=True)
class Display:
    name: str
    connected: bool
    active: bool
    primary: bool
    resolution: tuple[int, int] | None
    position: tuple[int, int] | None
    kind: str  # "built-in" or "external"
    preferred_resolution: tuple[int, int] | None = None


def _kind_of(name: str) -> str:
    return "built-in" if name.startswith(_BUILTIN_PREFIXES) else "external"


def parse_xrandr(output: str) -> list[Display]:
    """Parse the output of `xrandr --query` into Display records."""
    displays = []
    pending: dict | None = None

    def flush():
        if pending is not None:
            displays.append(Display(**pending))

    for line in output.splitlines():
        if not line:
            continue
        if not line[0].isspace():
            match = _HEADER_RE.match(line)
            if not match:
                continue  # e.g. the "Screen 0: ..." summary line
            flush()
            w, h, x, y = match.group("w"), match.group("h"), match.group("x"), match.group("y")
            resolution = (int(w), int(h)) if w and h else None
            position = (int(x), int(y)) if x and y else None
            name = match.group("name")
            pending = dict(
                name=name,
                connected=match.group("status") == "connected",
                active=resolution is not None,
                primary=match.group("primary") is not None,
                resolution=resolution,
                position=position,
                kind=_kind_of(name),
                preferred_resolution=None,
            )
        elif pending is not None and pending["preferred_resolution"] is None:
            mode_match = _MODE_RE.match(line)
            if mode_match and "+" in mode_match.group("rates"):
                pending["preferred_resolution"] = (
                    int(mode_match.group("w")),
                    int(mode_match.group("h")),
                )
    flush()
    return displays


def _run_xrandr(args: list[str]) -> str:
    try:
        result = subprocess.run(
            ["xrandr", *args],
            capture_output=True,
            text=True,
            check=True,
        )
    except FileNotFoundError as exc:
        raise XrandrError("xrandr not found; chdisp requires xrandr on X11") from exc
    except subprocess.CalledProcessError as exc:
        raise XrandrError(f"xrandr failed: {exc.stderr.strip()}") from exc
    return result.stdout


def run_xrandr() -> str:
    """Invoke `xrandr --query` and return its stdout."""
    return _run_xrandr(["--query"])


def apply_xrandr(args: list[str]) -> None:
    """Invoke xrandr with output/mode/position arguments to apply a layout."""
    _run_xrandr(args)


def list_displays() -> list[Display]:
    """Return the current state of all display outputs."""
    return parse_xrandr(run_xrandr())
