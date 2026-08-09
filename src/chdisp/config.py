"""Load, validate, and prime chdisp's config.toml.

Configuration separates host-specific identity (which xrandr "output" a
logical display name maps to on this machine) from host-generic profiles
(where a logical display should sit relative to another, expressed as a
compass direction). Profiles are portable across hosts as long as each
host's [host.<hostname>.display] table defines the same logical names.

tomlkit is used throughout so priming a config file only adds missing
entries and never disturbs the user's existing comments or formatting.
"""

from __future__ import annotations

import os
import socket
from dataclasses import dataclass
from pathlib import Path

import tomlkit

from .displays import Display

ENV_CONFIG_PATH = "CHDISP_CONFIG"

_DIRECTION_ALIASES = {
    "n": "north",
    "north": "north",
    "s": "south",
    "south": "south",
    "e": "east",
    "east": "east",
    "w": "west",
    "west": "west",
    "ne": "northeast",
    "northeast": "northeast",
    "nw": "northwest",
    "northwest": "northwest",
    "se": "southeast",
    "southeast": "southeast",
    "sw": "southwest",
    "southwest": "southwest",
}


class ConfigError(RuntimeError):
    """Raised for invalid or unresolvable chdisp configuration."""


def parse_direction(value: str) -> str:
    """Normalize a cardinal/intercardinal direction name or abbreviation."""
    try:
        return _DIRECTION_ALIASES[value.strip().lower()]
    except KeyError:
        raise ConfigError(
            f"invalid direction {value!r}; expected a cardinal/intercardinal "
            "name or abbreviation (e.g. north, n, southwest, sw)"
        )


def hostname() -> str:
    """Short hostname used to key [host.<hostname>] config sections."""
    return socket.gethostname().split(".")[0]


def default_config_path() -> Path:
    xdg_config_home = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg_config_home) if xdg_config_home else Path.home() / ".config"
    return base / "chdisp" / "config.toml"


def resolve_config_path(cli_path: str | os.PathLike[str] | None) -> Path:
    """Resolve the config file path: CLI option > CHDISP_CONFIG env > XDG default."""
    if cli_path is not None:
        return Path(cli_path)
    env_path = os.environ.get(ENV_CONFIG_PATH)
    if env_path:
        return Path(env_path)
    return default_config_path()


def load_document(path: Path) -> tomlkit.TOMLDocument:
    if path.exists():
        return tomlkit.parse(path.read_text())
    return tomlkit.document()


def save_document(path: Path, doc: tomlkit.TOMLDocument) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(tomlkit.dumps(doc))


# --- reading host/profile data -------------------------------------------------


@dataclass(frozen=True)
class ProfileDisplay:
    gravity: str | None
    relative_to: str | None


@dataclass(frozen=True)
class Profile:
    name: str
    anchor: str
    displays: dict[str, ProfileDisplay]


def parse_host_displays(doc: tomlkit.TOMLDocument, host: str) -> dict[str, str]:
    """Return {logical_name: output_name} for the given host, if defined."""
    display_table = doc.get("host", {}).get(host, {}).get("display", {})
    return {str(k): str(v) for k, v in display_table.items()}


def parse_profiles(doc: tomlkit.TOMLDocument) -> dict[str, Profile]:
    """Parse and validate all [profile.<name>] tables."""
    profiles: dict[str, Profile] = {}
    for name, body in doc.get("profile", {}).items():
        anchor = body.get("anchor")
        if not anchor:
            raise ConfigError(f"profile {name!r} is missing required 'anchor'")
        anchor = str(anchor)

        displays: dict[str, ProfileDisplay] = {}
        display_table = body.get("display", {})
        for disp_name, disp_body in display_table.items():
            disp_name = str(disp_name)
            gravity_raw = disp_body.get("gravity")
            gravity = parse_direction(gravity_raw) if gravity_raw else None
            if disp_name != anchor and gravity is None:
                raise ConfigError(
                    f"profile {name!r} display {disp_name!r} needs a 'gravity' "
                    f"(it is not the anchor {anchor!r})"
                )
            relative_to = str(disp_body.get("relative_to", anchor))
            if relative_to == disp_name:
                raise ConfigError(
                    f"profile {name!r} display {disp_name!r} cannot be relative to itself"
                )
            if relative_to != anchor and relative_to not in display_table:
                raise ConfigError(
                    f"profile {name!r} display {disp_name!r} has relative_to "
                    f"{relative_to!r}, which is not the anchor or another display "
                    "in this profile"
                )
            displays[disp_name] = ProfileDisplay(gravity=gravity, relative_to=relative_to)

        profiles[str(name)] = Profile(name=str(name), anchor=anchor, displays=displays)
    return profiles


# --- priming --------------------------------------------------------------------


def guess_logical_names(discovered: list[Display]) -> dict[str, str]:
    """Guess {output_name: logical_name} for connected displays.

    A single display of a kind ("built-in"/"external") is named after its
    kind; multiple displays of the same kind get numbered suffixes.
    """
    by_kind: dict[str, list[str]] = {}
    for d in discovered:
        if not d.connected:
            continue
        by_kind.setdefault(d.kind, []).append(d.name)

    guesses: dict[str, str] = {}
    for kind, names in by_kind.items():
        names = sorted(names)
        if len(names) == 1:
            guesses[names[0]] = kind
        else:
            for i, name in enumerate(names, start=1):
                guesses[name] = f"{kind}-{i}"
    return guesses


def prime_host_section(
    doc: tomlkit.TOMLDocument, host: str, discovered: list[Display]
) -> list[str]:
    """Add missing logical-name -> output mappings for `host`. Idempotent.

    Never overwrites or renames a mapping the user already has, even if it
    no longer matches our current guess.
    """
    guesses = guess_logical_names(discovered)
    if not guesses:
        return []

    if "host" not in doc:
        doc["host"] = tomlkit.table(is_super_table=True)
    host_table = doc["host"]

    if host not in host_table:
        host_table[host] = tomlkit.table(is_super_table=True)
    host_entry = host_table[host]

    if "display" not in host_entry:
        host_entry["display"] = tomlkit.table()
    display_table = host_entry["display"]

    mapped_outputs = {str(v) for v in display_table.values()}
    used_names = {str(k) for k in display_table.keys()}

    changes = []
    for output, guess in sorted(guesses.items()):
        if output in mapped_outputs:
            continue

        name = guess
        suffix = 1
        while name in used_names:
            suffix += 1
            name = f"{guess}-{suffix}"

        display_table[name] = output
        used_names.add(name)
        changes.append(f'host.{host}.display.{name} = "{output}"')

    return changes


EXAMPLE_PROFILES = [
    (
        "projector",
        [
            "Places the external display above (north of) the built-in panel,",
            "e.g. for presenting through a ceiling projector.",
        ],
        "north",
    ),
    (
        "side-by-side",
        [
            "Extends the external display to the right (east of) the built-in panel.",
        ],
        "east",
    ),
]


def ensure_example_profiles(doc: tomlkit.TOMLDocument) -> list[str]:
    """Add each example profile that isn't already defined, by name. Idempotent."""
    existing = set(doc.get("profile", {}).keys())
    changes = []

    for name, comment_lines, gravity in EXAMPLE_PROFILES:
        if name in existing:
            continue

        entry = tomlkit.table()
        for line in comment_lines:
            entry.add(tomlkit.comment(line))
        entry.add("anchor", "built-in")
        display = tomlkit.table(is_super_table=True)
        external = tomlkit.table()
        external.add("gravity", gravity)
        display["external"] = external
        entry["display"] = display

        if "profile" not in doc:
            doc["profile"] = tomlkit.table(is_super_table=True)
        doc["profile"][name] = entry
        changes.append(f"profile.{name} (example: anchor=built-in, external gravity={gravity})")

    return changes
