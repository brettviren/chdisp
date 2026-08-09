from chdisp.displays import parse_xrandr

XRANDR_OUTPUT = """\
Screen 0: minimum 320 x 200, current 3840 x 1080, maximum 16384 x 16384
eDP-1 connected primary 1920x1080+1920+0 (normal left inverted right x axis y axis) 344mm x 193mm
   1920x1080     60.00*+  59.97    59.96    59.93
   1680x1050     59.95    59.88
DP-1 connected 1920x1080+0+0 (normal left inverted right x axis y axis) 531mm x 299mm
   1920x1080     60.00*+
DP-2 connected (normal left inverted right x axis y axis)
   1920x1080     60.00
HDMI-1 disconnected (normal left inverted right x axis y axis)
"""


def test_parse_connected_active_primary_builtin():
    displays = {d.name: d for d in parse_xrandr(XRANDR_OUTPUT)}
    edp = displays["eDP-1"]
    assert edp.connected is True
    assert edp.active is True
    assert edp.primary is True
    assert edp.resolution == (1920, 1080)
    assert edp.position == (1920, 0)
    assert edp.kind == "built-in"


def test_parse_connected_active_external_not_primary():
    displays = {d.name: d for d in parse_xrandr(XRANDR_OUTPUT)}
    dp1 = displays["DP-1"]
    assert dp1.connected is True
    assert dp1.active is True
    assert dp1.primary is False
    assert dp1.resolution == (1920, 1080)
    assert dp1.position == (0, 0)
    assert dp1.kind == "external"


def test_parse_connected_but_inactive():
    displays = {d.name: d for d in parse_xrandr(XRANDR_OUTPUT)}
    dp2 = displays["DP-2"]
    assert dp2.connected is True
    assert dp2.active is False
    assert dp2.resolution is None
    assert dp2.position is None


def test_parse_disconnected():
    displays = {d.name: d for d in parse_xrandr(XRANDR_OUTPUT)}
    hdmi = displays["HDMI-1"]
    assert hdmi.connected is False
    assert hdmi.active is False
    assert hdmi.kind == "external"


def test_parse_ignores_screen_summary_and_mode_lines():
    displays = parse_xrandr(XRANDR_OUTPUT)
    assert len(displays) == 4


def test_parse_empty_output():
    assert parse_xrandr("") == []
