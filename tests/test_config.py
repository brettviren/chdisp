from pathlib import Path

import pytest
import tomlkit

from chdisp import config
from chdisp.displays import Display

BUILTIN = Display("eDP-1", True, True, True, (1920, 1080), (0, 0), "built-in")
EXTERNAL = Display("HDMI-1", True, True, False, (1920, 1080), (1920, 0), "external")
OFF_EXTERNAL = Display("DP-1", False, False, False, None, None, "external")
EXTERNAL_2 = Display("DP-2", True, True, False, (1920, 1080), (3840, 0), "external")


# --- direction parsing -----------------------------------------------------


@pytest.mark.parametrize(
    "value,expected",
    [
        ("north", "north"),
        ("N", "north"),
        ("southwest", "southwest"),
        ("sw", "southwest"),
        ("  Ne ", "northeast"),
    ],
)
def test_parse_direction_valid(value, expected):
    assert config.parse_direction(value) == expected


def test_parse_direction_invalid():
    with pytest.raises(config.ConfigError):
        config.parse_direction("up")


# --- path resolution ---------------------------------------------------------


def test_resolve_config_path_cli_wins(monkeypatch):
    monkeypatch.setenv(config.ENV_CONFIG_PATH, "/env/config.toml")
    assert config.resolve_config_path("/cli/config.toml") == Path("/cli/config.toml")


def test_resolve_config_path_env_used_when_no_cli(monkeypatch):
    monkeypatch.setenv(config.ENV_CONFIG_PATH, "/env/config.toml")
    assert config.resolve_config_path(None) == Path("/env/config.toml")


def test_resolve_config_path_default(monkeypatch):
    monkeypatch.delenv(config.ENV_CONFIG_PATH, raising=False)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setattr(Path, "home", lambda: Path("/home/u"))
    assert config.resolve_config_path(None) == Path("/home/u/.config/chdisp/config.toml")


def test_resolve_config_path_xdg_config_home(monkeypatch):
    monkeypatch.delenv(config.ENV_CONFIG_PATH, raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", "/xdg")
    assert config.resolve_config_path(None) == Path("/xdg/chdisp/config.toml")


# --- guessing logical names -------------------------------------------------


def test_guess_logical_names_single_of_each_kind():
    guesses = config.guess_logical_names([BUILTIN, EXTERNAL])
    assert guesses == {"eDP-1": "built-in", "HDMI-1": "external"}


def test_guess_logical_names_ignores_disconnected():
    guesses = config.guess_logical_names([BUILTIN, OFF_EXTERNAL])
    assert guesses == {"eDP-1": "built-in"}


def test_guess_logical_names_numbers_multiple_of_a_kind():
    # names are sorted before numbering, so DP-2 < HDMI-1 alphabetically
    guesses = config.guess_logical_names([BUILTIN, EXTERNAL, EXTERNAL_2])
    assert guesses == {"eDP-1": "built-in", "DP-2": "external-1", "HDMI-1": "external-2"}


# --- priming host section ---------------------------------------------------


def test_prime_host_section_adds_missing_mappings():
    doc = tomlkit.document()
    changes = config.prime_host_section(doc, "myhost", [BUILTIN, EXTERNAL])
    assert config.parse_host_displays(doc, "myhost") == {
        "built-in": "eDP-1",
        "external": "HDMI-1",
    }
    assert len(changes) == 2


def test_prime_host_section_is_idempotent():
    doc = tomlkit.document()
    config.prime_host_section(doc, "myhost", [BUILTIN, EXTERNAL])
    changes = config.prime_host_section(doc, "myhost", [BUILTIN, EXTERNAL])
    assert changes == []


def test_prime_host_section_respects_user_renamed_mapping():
    doc = tomlkit.document()
    config.prime_host_section(doc, "myhost", [BUILTIN, EXTERNAL])
    doc["host"]["myhost"]["display"]["panel"] = doc["host"]["myhost"]["display"].pop("built-in")

    changes = config.prime_host_section(doc, "myhost", [BUILTIN, EXTERNAL])

    assert changes == []
    assert config.parse_host_displays(doc, "myhost") == {
        "panel": "eDP-1",
        "external": "HDMI-1",
    }


def test_prime_host_section_preserves_comments():
    src = '# a note\n[host.myhost.display]\nbuilt-in = "eDP-1"  # inline\n'
    doc = tomlkit.parse(src)
    config.prime_host_section(doc, "myhost", [BUILTIN, EXTERNAL])
    text = tomlkit.dumps(doc)
    assert "# a note" in text
    assert "# inline" in text


# --- example profiles --------------------------------------------------------


def test_ensure_example_profiles_adds_when_missing():
    doc = tomlkit.document()
    changes = config.ensure_example_profiles(doc)
    assert changes
    profiles = config.parse_profiles(doc)
    assert "projector" in profiles
    assert profiles["projector"].anchor == "built-in"
    assert profiles["projector"].displays["external"].gravity == "north"


def test_ensure_example_profiles_idempotent():
    doc = tomlkit.document()
    config.ensure_example_profiles(doc)
    assert config.ensure_example_profiles(doc) == []


def test_ensure_example_profiles_leaves_user_customized_profile_alone():
    doc = tomlkit.document()
    config.ensure_example_profiles(doc)
    doc["profile"]["projector"]["display"]["external"]["gravity"] = "south"

    config.ensure_example_profiles(doc)

    profiles = config.parse_profiles(doc)
    assert profiles["projector"].displays["external"].gravity == "south"


# --- parsing / validating profiles -------------------------------------------


def test_parse_profiles_missing_anchor():
    doc = tomlkit.parse("[profile.bad]\n")
    with pytest.raises(config.ConfigError):
        config.parse_profiles(doc)


def test_parse_profiles_non_anchor_missing_gravity():
    doc = tomlkit.parse(
        "[profile.bad]\nanchor = 'built-in'\n[profile.bad.display.external]\n"
    )
    with pytest.raises(config.ConfigError):
        config.parse_profiles(doc)


def test_parse_profiles_relative_to_unknown_display():
    doc = tomlkit.parse(
        "[profile.bad]\n"
        "anchor = 'built-in'\n"
        "[profile.bad.display.external]\n"
        "gravity = 'north'\n"
        "relative_to = 'nonexistent'\n"
    )
    with pytest.raises(config.ConfigError):
        config.parse_profiles(doc)


def test_parse_profiles_explicit_relative_to():
    doc = tomlkit.parse(
        "[profile.three]\n"
        "anchor = 'built-in'\n"
        "[profile.three.display.left]\n"
        "gravity = 'west'\n"
        "[profile.three.display.far-left]\n"
        "gravity = 'west'\n"
        "relative_to = 'left'\n"
    )
    profiles = config.parse_profiles(doc)
    assert profiles["three"].displays["far-left"].relative_to == "left"


# --- load/save round trip -----------------------------------------------------


def test_load_document_missing_file_returns_empty(tmp_path):
    doc = config.load_document(tmp_path / "nope.toml")
    assert dict(doc) == {}


def test_save_and_load_round_trip(tmp_path):
    path = tmp_path / "nested" / "config.toml"
    doc = tomlkit.document()
    config.prime_host_section(doc, "myhost", [BUILTIN, EXTERNAL])
    config.save_document(path, doc)

    reloaded = config.load_document(path)
    assert config.parse_host_displays(reloaded, "myhost") == {
        "built-in": "eDP-1",
        "external": "HDMI-1",
    }
