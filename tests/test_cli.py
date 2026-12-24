from click.shell_completion import ShellComplete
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


def write_config(path, text):
    path.write_text(text)
    return path


PROJECTOR_CONFIG = """\
[host.testhost.display]
built-in = "eDP-1"
external = "HDMI-1"

[profile.projector]
anchor = "built-in"

[profile.projector.display.external]
gravity = "north"
"""


def test_apply_no_args_lists_profiles(tmp_path, monkeypatch):
    path = write_config(tmp_path / "config.toml", PROJECTOR_CONFIG)

    result = CliRunner().invoke(main, ["--config", str(path), "apply"])

    assert result.exit_code == 0
    assert "Usage:" in result.output
    assert "projector" in result.output


def test_apply_unknown_profile_errors(tmp_path):
    path = write_config(tmp_path / "config.toml", PROJECTOR_CONFIG)

    result = CliRunner().invoke(main, ["--config", str(path), "apply", "bogus"])

    assert result.exit_code != 0
    assert "no such profile" in result.output
    assert "projector" in result.output


def test_apply_no_host_mapping_errors(tmp_path, monkeypatch):
    path = write_config(tmp_path / "config.toml", "[profile.projector]\nanchor = 'built-in'\n")
    monkeypatch.setattr(config, "hostname", lambda: "testhost")

    result = CliRunner().invoke(main, ["--config", str(path), "apply", "projector"])

    assert result.exit_code != 0
    assert "no display mapping" in result.output


def test_apply_dry_run_prints_xrandr_command_and_does_not_run(tmp_path, monkeypatch):
    path = write_config(tmp_path / "config.toml", PROJECTOR_CONFIG)
    monkeypatch.setattr(config, "hostname", lambda: "testhost")
    monkeypatch.setattr(
        displays,
        "list_displays",
        lambda: [make_display(), make_display(name="HDMI-1", primary=False, kind="external")],
    )

    def fail_if_called(args):
        raise AssertionError("apply_xrandr should not run in --dry-run")

    monkeypatch.setattr(displays, "apply_xrandr", fail_if_called)

    result = CliRunner().invoke(main, ["--config", str(path), "apply", "projector", "--dry-run"])

    assert result.exit_code == 0
    assert "xrandr --output eDP-1" in result.output
    assert "--output HDMI-1" in result.output


def test_apply_runs_xrandr_and_warns_about_dropped_display(tmp_path, monkeypatch):
    path = write_config(tmp_path / "config.toml", PROJECTOR_CONFIG)
    monkeypatch.setattr(config, "hostname", lambda: "testhost")
    # only the built-in is actually connected; HDMI-1 in the profile is not
    monkeypatch.setattr(displays, "list_displays", lambda: [make_display()])

    captured = {}
    monkeypatch.setattr(displays, "apply_xrandr", lambda args: captured.setdefault("args", args))

    result = CliRunner().invoke(main, ["--config", str(path), "apply", "projector"])

    assert result.exit_code == 0
    assert "warning:" in result.output
    assert "external" in result.output
    assert captured["args"] == ["--output", "eDP-1", "--mode", "1920x1080", "--pos", "0x0"]
    assert "eDP-1" in result.output


def test_apply_reports_xrandr_failure(tmp_path, monkeypatch):
    path = write_config(tmp_path / "config.toml", PROJECTOR_CONFIG)
    monkeypatch.setattr(config, "hostname", lambda: "testhost")
    monkeypatch.setattr(
        displays,
        "list_displays",
        lambda: [make_display(), make_display(name="HDMI-1", primary=False, kind="external")],
    )

    def raise_error(args):
        raise displays.XrandrError("xrandr failed: boom")

    monkeypatch.setattr(displays, "apply_xrandr", raise_error)

    result = CliRunner().invoke(main, ["--config", str(path), "apply", "projector"])

    assert result.exit_code != 0
    assert "boom" in result.output


def test_completions_command(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "conf"))
    # A broken config must not stop completions from being generated.
    bad = tmp_path / "bad.toml"
    bad.write_text("not [valid toml")
    invoke = CliRunner().invoke

    res = invoke(main, ["--config", str(bad), "completions", "-s", "bash"])
    assert res.exit_code == 0, res.output
    assert "_CHDISP_COMPLETE=bash_complete" in res.output

    out = tmp_path / "x" / "_chdisp"
    assert invoke(main, ["completions", "-s", "zsh", "-o", str(out)]).exit_code == 0
    assert out.read_text().startswith("#compdef chdisp")
    res = invoke(main, ["completions", "-s", "zsh", "-o", str(out)])
    assert res.exit_code != 0 and "--force" in res.output
    assert invoke(main, ["completions", "-s", "zsh", "-o", str(out), "-f"]).exit_code == 0

    res = invoke(main, ["completions", "-s", "fish", "-i"])
    path = tmp_path / "conf" / "fish" / "completions" / "chdisp.fish"
    assert res.exit_code == 0 and res.output.strip() == str(path)
    assert "fish_complete" in path.read_text()

    res = invoke(main, ["completions", "-s", "bash", "-i"])
    assert res.output.strip() == str(tmp_path / "data" / "bash-completion" / "completions" / "chdisp")
    assert invoke(main, ["completions", "-s", "zsh", "-i"]).exit_code != 0
    assert invoke(main, ["completions", "-s", "bash", "-i", "-o", str(out)]).exit_code != 0


def complete(args, incomplete=""):
    items = ShellComplete(main, {}, "chdisp", "").get_completions(args, incomplete)
    return {i.value: i.help for i in items}


def test_complete_profile(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "conf"))
    monkeypatch.delenv("CHDISP_CONFIG", raising=False)
    assert complete(["apply"]) == {}
    assert not (tmp_path / "conf").exists()

    doc = config.load_document(tmp_path / "none")
    config.ensure_example_profiles(doc)
    config.save_document(tmp_path / "conf" / "chdisp" / "config.toml", doc)
    assert complete(["apply"]) == {
        "projector": "external north of built-in",
        "side-by-side": "external east of built-in",
    }
    assert list(complete(["apply"], "p")) == ["projector"]
    assert complete(["apply", "projector"]) == {}

    other = tmp_path / "other.toml"
    other.write_text('[profile.solo]\nanchor = "built-in"\n')
    assert complete(["--config", str(other), "apply"]) == {"solo": "only built-in"}
    monkeypatch.setenv("CHDISP_CONFIG", str(other))
    assert list(complete(["apply"])) == ["solo"]

    other.write_text("not [valid toml")
    assert complete(["apply"]) == {}
    other.write_text("[profile.no-anchor]\n")
    assert complete(["apply"]) == {}
