import tomlkit
import pytest

from chdisp import config, layout
from chdisp.displays import Display

BUILTIN = Display("eDP-1", True, True, True, (1920, 1080), (0, 0), "built-in")
EXTERNAL = Display("HDMI-1", True, True, False, (2560, 1440), (1920, 0), "external")
EXTERNAL_OFFLINE = Display("HDMI-1", False, False, False, None, None, "external")
EXTERNAL2_ONLINE = Display("DP-1", True, True, False, (1920, 1080), None, "external")
INACTIVE_WITH_PREFERRED = Display(
    "DP-2", True, False, False, None, None, "external", preferred_resolution=(1024, 768)
)
INACTIVE_NO_MODES = Display("DP-3", True, False, False, None, None, "external")


def profile(anchor="built-in", **displays):
    return config.Profile(name="test", anchor=anchor, displays=displays)


def pd(gravity, relative_to="built-in"):
    return config.ProfileDisplay(gravity=gravity, relative_to=relative_to)


# --- geometry ----------------------------------------------------------------


@pytest.mark.parametrize(
    "gravity,expected_offset",
    [
        ("north", (0, -400)),
        ("south", (0, 300)),
        ("east", (200, 0)),
        ("west", (-100, 0)),
        ("northeast", (200, -400)),
        ("northwest", (-100, -400)),
        ("southeast", (200, 300)),
        ("southwest", (-100, 300)),
    ],
)
def test_place_all_directions(gravity, expected_offset):
    pos = layout._place(gravity, (0, 0), ref_size=(200, 300), own_size=(100, 400))
    assert pos == expected_offset


def test_place_is_relative_to_a_nonzero_reference_position():
    pos = layout._place("east", (50, 60), ref_size=(200, 300), own_size=(100, 400))
    assert pos == (250, 60)


# --- resolve_profile: happy path ----------------------------------------------


def test_resolve_profile_places_external_relative_to_anchor():
    p = profile(external=pd("north"))
    host_displays = {"built-in": "eDP-1", "external": "HDMI-1"}
    planned, warnings = layout.resolve_profile(p, host_displays, [BUILTIN, EXTERNAL])

    assert warnings == []
    by_name = {pl.logical_name: pl for pl in planned}
    assert by_name["built-in"].position == (0, 0)
    assert by_name["external"].position == (0, -1440)
    assert by_name["external"].resolution == (2560, 1440)


def test_resolve_profile_uses_preferred_resolution_when_inactive():
    p = profile(external=pd("east"))
    host_displays = {"built-in": "eDP-1", "external": "DP-2"}
    planned, _ = layout.resolve_profile(p, host_displays, [BUILTIN, INACTIVE_WITH_PREFERRED])

    external = next(pl for pl in planned if pl.logical_name == "external")
    assert external.resolution == (1024, 768)


def test_resolve_profile_raises_when_no_resolution_known():
    p = profile(external=pd("east"))
    host_displays = {"built-in": "eDP-1", "external": "DP-3"}
    with pytest.raises(layout.LayoutError):
        layout.resolve_profile(p, host_displays, [BUILTIN, INACTIVE_NO_MODES])


# --- dropping unavailable displays --------------------------------------------


def test_resolve_profile_drops_disconnected_output_with_warning():
    p = profile(external=pd("north"))
    host_displays = {"built-in": "eDP-1", "external": "HDMI-1"}
    planned, warnings = layout.resolve_profile(p, host_displays, [BUILTIN, EXTERNAL_OFFLINE])

    assert [pl.logical_name for pl in planned] == ["built-in"]
    assert len(warnings) == 1
    assert "external" in warnings[0] and "not connected" in warnings[0]


def test_resolve_profile_drops_unmapped_logical_name_with_warning():
    p = profile(external=pd("north"))
    host_displays = {"built-in": "eDP-1"}  # "external" never primed for this host
    planned, warnings = layout.resolve_profile(p, host_displays, [BUILTIN])

    assert [pl.logical_name for pl in planned] == ["built-in"]
    assert len(warnings) == 1
    assert "no output mapped" in warnings[0]


def test_resolve_profile_cascades_drop_to_dependents():
    p = profile(
        external=pd("north"),
        external2=pd("north", relative_to="external"),
    )
    host_displays = {"built-in": "eDP-1", "external": "HDMI-1", "external2": "DP-1"}
    planned, warnings = layout.resolve_profile(
        p, host_displays, [BUILTIN, EXTERNAL_OFFLINE, EXTERNAL2_ONLINE]
    )

    assert [pl.logical_name for pl in planned] == ["built-in"]
    assert len(warnings) == 2
    assert any("external2" in w and "dropped" in w for w in warnings)


def test_resolve_profile_raises_when_anchor_dropped():
    p = profile(external=pd("north"))
    host_displays = {"built-in": "eDP-1", "external": "HDMI-1"}
    builtin_offline = Display("eDP-1", False, False, False, None, None, "built-in")
    with pytest.raises(layout.LayoutError, match="built-in"):
        layout.resolve_profile(p, host_displays, [builtin_offline, EXTERNAL])


def test_resolve_profile_raises_on_cyclic_relative_to():
    doc = tomlkit.parse(
        "[profile.cyc]\n"
        "anchor = 'built-in'\n"
        "[profile.cyc.display.a]\n"
        "gravity = 'east'\n"
        "relative_to = 'b'\n"
        "[profile.cyc.display.b]\n"
        "gravity = 'east'\n"
        "relative_to = 'a'\n"
    )
    p = config.parse_profiles(doc)["cyc"]
    host_displays = {"built-in": "eDP-1", "a": "HDMI-1", "b": "DP-1"}
    with pytest.raises(layout.LayoutError, match="cyclic"):
        layout.resolve_profile(p, host_displays, [BUILTIN, EXTERNAL, EXTERNAL2_ONLINE])
