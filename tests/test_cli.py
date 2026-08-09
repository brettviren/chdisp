from click.testing import CliRunner

from chdisp import config, displays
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


def test_config_writes_primed_file(tmp_path, monkeypatch):
    outputs = [make_display(), make_display(name="HDMI-1", primary=False, kind="external")]
    monkeypatch.setattr(displays, "list_displays", lambda: outputs)
    monkeypatch.setattr(config, "hostname", lambda: "testhost")
    path = tmp_path / "config.toml"

    result = CliRunner().invoke(main, ["--config", str(path), "config"])

    assert result.exit_code == 0
    assert "Added" in result.output
    assert path.exists()
    doc = config.load_document(path)
    assert config.parse_host_displays(doc, "testhost") == {
        "built-in": "eDP-1",
        "external": "HDMI-1",
    }
    assert "projector" in config.parse_profiles(doc)


def test_config_dry_run_does_not_write(tmp_path, monkeypatch):
    monkeypatch.setattr(displays, "list_displays", lambda: [make_display()])
    monkeypatch.setattr(config, "hostname", lambda: "testhost")
    path = tmp_path / "config.toml"

    result = CliRunner().invoke(main, ["--config", str(path), "config", "--dry-run"])

    assert result.exit_code == 0
    assert "Would add" in result.output
    assert not path.exists()


def test_config_second_run_reports_no_changes(tmp_path, monkeypatch):
    monkeypatch.setattr(displays, "list_displays", lambda: [make_display()])
    monkeypatch.setattr(config, "hostname", lambda: "testhost")
    path = tmp_path / "config.toml"
    runner = CliRunner()

    runner.invoke(main, ["--config", str(path), "config"])
    result = runner.invoke(main, ["--config", str(path), "config"])

    assert result.exit_code == 0
    assert "No changes" in result.output


def test_config_uses_env_var_when_no_cli_option(tmp_path, monkeypatch):
    monkeypatch.setattr(displays, "list_displays", lambda: [make_display()])
    monkeypatch.setattr(config, "hostname", lambda: "testhost")
    path = tmp_path / "config.toml"
    monkeypatch.setenv(config.ENV_CONFIG_PATH, str(path))

    result = CliRunner().invoke(main, ["config"])

    assert result.exit_code == 0
    assert path.exists()


def test_config_reports_xrandr_error(monkeypatch):
    def raise_error():
        raise displays.XrandrError("xrandr not found; chdisp requires xrandr on X11")

    monkeypatch.setattr(displays, "list_displays", raise_error)

    result = CliRunner().invoke(main, ["config"])

    assert result.exit_code != 0
    assert "xrandr not found" in result.output
