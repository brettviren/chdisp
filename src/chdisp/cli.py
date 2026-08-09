import click

from . import displays

CONTEXT_SETTINGS = {"help_option_names": ["-h", "--help"]}


@click.group(invoke_without_command=True, context_settings=CONTEXT_SETTINGS)
@click.pass_context
def main(ctx: click.Context) -> None:
    """chdisp: configure X11 display outputs."""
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
