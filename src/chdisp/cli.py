import click
from click.shell_completion import CompletionItem

from . import config, displays, layout
from .completions import add_completions

CONTEXT_SETTINGS = {"help_option_names": ["-h", "--help"]}


@click.group(invoke_without_command=True, context_settings=CONTEXT_SETTINGS)
@click.option(
    "--config",
    "config_path",
    type=click.Path(dir_okay=False),
    default=None,
    help="Path to config.toml (default: $CHDISP_CONFIG or the XDG config location).",
)
@click.pass_context
def main(ctx: click.Context, config_path: str | None) -> None:
    """chdisp: configure X11 display outputs."""
    ctx.ensure_object(dict)
    ctx.obj["config_path"] = config_path
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())


add_completions(main, "chdisp")


@main.command("list")
def list_cmd() -> None:
    """List discovered display outputs and their state."""
    try:
        outputs = displays.list_displays()
    except displays.XrandrError as exc:
        raise click.ClickException(str(exc))

    if not outputs:
        click.echo("No display outputs detected.")
        return

    headers = ("OUTPUT", "STATUS", "ACTIVE", "PRIMARY", "RESOLUTION", "POSITION", "KIND")
    rows = [headers]
    for d in outputs:
        rows.append(
            (
                d.name,
                "connected" if d.connected else "disconnected",
                "yes" if d.active else "no",
                "yes" if d.primary else "no",
                f"{d.resolution[0]}x{d.resolution[1]}" if d.resolution else "-",
                f"+{d.position[0]}+{d.position[1]}" if d.position else "-",
                d.kind,
            )
        )

    widths = [max(len(row[i]) for row in rows) for i in range(len(headers))]
    for i, row in enumerate(rows):
        line = "  ".join(cell.ljust(widths[c]) for c, cell in enumerate(row))
        click.echo(line)
        if i == 0:
            click.echo("  ".join("-" * w for w in widths))


@main.command("config")
@click.option(
    "--dry-run", is_flag=True, help="Show what would change without writing the file."
)
@click.pass_context
def config_cmd(ctx: click.Context, dry_run: bool) -> None:
    """Prime this host's display config and seed example profiles."""
    path = config.resolve_config_path(ctx.obj.get("config_path"))

    try:
        outputs = displays.list_displays()
    except displays.XrandrError as exc:
        raise click.ClickException(str(exc))

    doc = config.load_document(path)
    host = config.hostname()
    changes = config.prime_host_section(doc, host, outputs)
    changes += config.ensure_example_profiles(doc)

    try:
        config.parse_profiles(doc)
    except config.ConfigError as exc:
        raise click.ClickException(f"refusing to write invalid config: {exc}")

    if not changes:
        click.echo(f"No changes; config up to date at {path}.")
        return

    verb = "Would add" if dry_run else "Added"
    for change in changes:
        click.echo(f"{verb}: {change}")

    if dry_run:
        click.echo(f"(dry run; {path} not written)")
        return

    config.save_document(path, doc)
    click.echo(f"Wrote {path}")


def complete_profile(
    ctx: click.Context, param: click.Parameter, incomplete: str
) -> list[CompletionItem]:
    """The configured profiles, for shell completion."""
    try:
        # click does not run main() to complete, so ctx.obj is not set
        path = config.resolve_config_path(ctx.find_root().params.get("config_path"))
        profiles = config.parse_profiles(config.load_document(path))
        return [
            CompletionItem(name, help=_describe_profile(profile))
            for name, profile in sorted(profiles.items())
            if name.startswith(incomplete)
        ]
    except Exception:  # a traceback would garble the command line being typed
        return []


def _describe_profile(profile: config.Profile) -> str:
    placed = [
        f"{name} {d.gravity} of {d.relative_to}"
        for name, d in profile.displays.items()
        if name != profile.anchor
    ]
    return " ".join((", ".join(placed) or f"only {profile.anchor}").split())


@main.command("apply")
@click.argument("profile_name", required=False, shell_complete=complete_profile)
@click.option(
    "--dry-run", is_flag=True, help="Print the xrandr command without running it."
)
@click.pass_context
def apply_cmd(ctx: click.Context, profile_name: str | None, dry_run: bool) -> None:
    """Apply PROFILE_NAME: position connected displays per its constraints."""
    path = config.resolve_config_path(ctx.obj.get("config_path"))
    doc = config.load_document(path)

    try:
        profiles = config.parse_profiles(doc)
    except config.ConfigError as exc:
        raise click.ClickException(str(exc))

    if profile_name is None:
        click.echo(ctx.get_help())
        click.echo()
        if profiles:
            click.echo("Available profiles: " + ", ".join(sorted(profiles)))
        else:
            click.echo(f"No profiles defined in {path}. Run 'chdisp config' to seed examples.")
        return

    if profile_name not in profiles:
        known = ", ".join(sorted(profiles)) or "none"
        raise click.ClickException(
            f"no such profile {profile_name!r} in {path} (known profiles: {known})"
        )

    host = config.hostname()
    host_displays = config.parse_host_displays(doc, host)
    if not host_displays:
        raise click.ClickException(
            f"no display mapping for host {host!r} in {path}; run 'chdisp config' first"
        )

    try:
        outputs = displays.list_displays()
    except displays.XrandrError as exc:
        raise click.ClickException(str(exc))

    try:
        planned, warnings = layout.resolve_profile(profiles[profile_name], host_displays, outputs)
    except layout.LayoutError as exc:
        raise click.ClickException(str(exc))

    for warning in warnings:
        click.echo(f"warning: {warning}", err=True)

    args = []
    for pd in planned:
        args += [
            "--output", pd.output,
            "--mode", f"{pd.resolution[0]}x{pd.resolution[1]}",
            "--pos", f"{pd.position[0]}x{pd.position[1]}",
        ]

    if dry_run:
        click.echo("xrandr " + " ".join(args))
        return

    try:
        displays.apply_xrandr(args)
    except displays.XrandrError as exc:
        raise click.ClickException(str(exc))

    for pd in planned:
        click.echo(
            f"{pd.logical_name} ({pd.output}): "
            f"{pd.resolution[0]}x{pd.resolution[1]}+{pd.position[0]}+{pd.position[1]}"
        )
