"""Solve a profile's gravity constraints against currently connected displays.

A profile's anchor is fixed at (0, 0); every other display in the profile
is placed relative to its `relative_to` reference (itself already placed)
using its `gravity` direction. Any profile display whose logical name has
no output mapped for this host, or whose output isn't currently connected,
is dropped with a warning -- and dropping cascades to anything positioned
relative to it.
"""

from __future__ import annotations

from dataclasses import dataclass

from .config import Profile
from .displays import Display


class LayoutError(RuntimeError):
    """Raised when a profile cannot be resolved into a concrete layout."""


@dataclass(frozen=True)
class PlannedDisplay:
    logical_name: str
    output: str
    resolution: tuple[int, int]
    position: tuple[int, int]


def _place(
    gravity: str,
    ref_pos: tuple[int, int],
    ref_size: tuple[int, int],
    own_size: tuple[int, int],
) -> tuple[int, int]:
    rx, ry = ref_pos
    rw, rh = ref_size
    ow, oh = own_size

    if gravity in ("north", "south"):
        dx = 0
    elif gravity == "east":
        dx = rw
    elif gravity == "west":
        dx = -ow
    elif gravity in ("northeast", "southeast"):
        dx = rw
    else:  # northwest, southwest
        dx = -ow

    if gravity in ("east", "west"):
        dy = 0
    elif gravity in ("north", "northeast", "northwest"):
        dy = -oh
    else:  # south, southeast, southwest
        dy = rh

    return (rx + dx, ry + dy)


def resolve_profile(
    profile: Profile, host_displays: dict[str, str], discovered: list[Display]
) -> tuple[list[PlannedDisplay], list[str]]:
    """Return (planned displays, warnings) for applying `profile` right now."""
    by_output = {d.name: d for d in discovered}
    warnings: list[str] = []
    dropped: set[str] = set()
    resolved: dict[str, Display] = {}

    for name in {profile.anchor, *profile.displays}:
        output = host_displays.get(name)
        if output is None:
            warnings.append(
                f"display {name!r} has no output mapped for this host in profile "
                f"{profile.name!r}; dropping it"
            )
            dropped.add(name)
            continue
        display = by_output.get(output)
        if display is None or not display.connected:
            warnings.append(
                f"display {name!r} ({output}) is not connected; dropping it from "
                f"profile {profile.name!r}"
            )
            dropped.add(name)
            continue
        resolved[name] = display

    changed = True
    while changed:
        changed = False
        for name, pd in profile.displays.items():
            if name in dropped or name not in resolved:
                continue
            if pd.relative_to in dropped:
                warnings.append(
                    f"display {name!r} is positioned relative_to {pd.relative_to!r}, "
                    f"which was dropped; dropping {name!r} too"
                )
                dropped.add(name)
                del resolved[name]
                changed = True

    if profile.anchor not in resolved:
        raise LayoutError(
            f"anchor display {profile.anchor!r} for profile {profile.name!r} "
            "is not connected"
        )

    def resolution_of(display: Display) -> tuple[int, int]:
        if display.resolution:
            return display.resolution
        if display.preferred_resolution:
            return display.preferred_resolution
        raise LayoutError(f"output {display.name!r} has no known resolution to use")

    sizes = {name: resolution_of(display) for name, display in resolved.items()}
    positions: dict[str, tuple[int, int]] = {profile.anchor: (0, 0)}

    pending = set(resolved) - {profile.anchor}
    while pending:
        progressed = False
        for name in list(pending):
            pd = profile.displays[name]
            if pd.relative_to in positions:
                positions[name] = _place(
                    pd.gravity, positions[pd.relative_to], sizes[pd.relative_to], sizes[name]
                )
                pending.discard(name)
                progressed = True
        if not progressed:
            raise LayoutError(
                f"profile {profile.name!r} has an unresolvable placement "
                f"(cyclic relative_to?) among: {sorted(pending)}"
            )

    planned = [
        PlannedDisplay(
            logical_name=name,
            output=resolved[name].name,
            resolution=sizes[name],
            position=positions[name],
        )
        for name in resolved
    ]
    return planned, warnings
