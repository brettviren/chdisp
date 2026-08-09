from click.testing import CliRunner

from chdisp import displays
from chdisp.cli import main


def make_display(**overrides):
    fields = dict(
        name="eDP-1",
        connected=True,
        active=True,
        primary=True,
        resolution=(1920, 1080),
        position=(0, 0),
        kind="built-in",
    )
    fields.update(overrides)
    return displays.Display(**fields)


def test_no_args_shows_help():
    result = CliRunner().invoke(main, [])
    assert result.exit_code == 0
    assert "Usage:" in result.output
    assert "list" in result.output


def test_help_flag_short_and_long():
    runner = CliRunner()
    for flag in ("-h", "--help"):
        result = runner.invoke(main, [flag])
        assert result.exit_code == 0
        assert "Usage:" in result.output


def test_list_prints_discovered_outputs(monkeypatch):
    outputs = [
        make_display(),
        make_display(
            name="HDMI-1",
            primary=False,
            kind="external",
            resolution=None,
            position=None,
            active=False,
        ),
    ]
    monkeypatch.setattr(displays, "list_displays", lambda: outputs)

    result = CliRunner().invoke(main, ["list"])

    assert result.exit_code == 0
    assert "eDP-1" in result.output
    assert "HDMI-1" in result.output
    assert "built-in" in result.output
    assert "external" in result.output
    assert "1920x1080" in result.output


def test_list_reports_no_outputs(monkeypatch):
    monkeypatch.setattr(displays, "list_displays", lambda: [])

    result = CliRunner().invoke(main, ["list"])

    assert result.exit_code == 0
    assert "No display outputs detected" in result.output


def test_list_reports_xrandr_error(monkeypatch):
    def raise_error():
        raise displays.XrandrError("xrandr not found; chdisp requires xrandr on X11")

    monkeypatch.setattr(displays, "list_displays", raise_error)

    result = CliRunner().invoke(main, ["list"])

    assert result.exit_code != 0
    assert "xrandr not found" in result.output
