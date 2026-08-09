import click

from . import config, displays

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
