import functools
from pathlib import Path

import click
import trio

from longmove import constants
from longmove import core
from longmove import util
from longmove.config_file import ConfigFile
from longmove.config_file import Server
from longmove.config_file import Site
from longmove.config_file import get_default_config_path

CONTEXT_SETTINGS = {"help_option_names": ["-h", "--help"]}


@click.group(context_settings=CONTEXT_SETTINGS)
@click.option("-v", "--verbose", count=True, help="display debug output")
@click.option(
    "--config-file",
    type=Path,
    default=get_default_config_path(),
    show_default=True,
    help="Path to a config file to use",
    envvar=constants.CONFIG_ENV_VAR,
)
@click.pass_context
def cli(ctx: click.Context, verbose: int, config_file: Path) -> None:
    util.configure_logging(verbose)
    # Subcommand contexts inherit obj, so this path is visible to every command.
    ctx.obj = config_file


def pass_config(f):
    """Load the ConfigFile at the root --config-file path and pass it to the
    decorated command as the config_file keyword argument.
    """

    @click.pass_context
    def new_func(ctx: click.Context, *args, **kwargs):
        cf = util.LongmoveConfig().convert(ctx.obj, None, ctx)
        return ctx.invoke(f, *args, config_file=cf, **kwargs)

    return functools.update_wrapper(new_func, f)


@cli.group()
def config() -> None:
    """Create or view the longmove config file."""


@config.command()
@click.pass_obj
def create(config_file: Path) -> None:
    """Create a longmove config file if one doesn't exist"""
    try:
        cf = ConfigFile.from_file(config_file)
    except FileNotFoundError:
        cf = ConfigFile(config_location=config_file)
    else:
        click.echo("Config file is up to date")
        return

    # Create the config dir if it doesn't exist.
    cf.config_location.parent.mkdir(parents=True, exist_ok=True)
    cf.to_file()
    click.echo(f"Wrote config file at {config_file}")


@config.command()
@pass_config
def show(config_file: ConfigFile) -> None:
    """Print the contents of the longmove config file"""
    path = config_file.config_location
    click.echo(path)
    click.echo(path.read_text(), nl=False)


@cli.group()
def register() -> None:
    """Add a server, site, directory, or file."""


@register.command()
@click.argument("name")
@click.option("--url", help="Url (hostname) of the server.", required=True)
@click.option("-u", "--username", help="Username on the server.", required=True)
@click.option(
    "--overwrite", help="Overwrite an existing server with this name.", is_flag=True
)
@pass_config
def server(
    name: str,
    url: str,
    username: str,
    overwrite: bool,
    config_file: ConfigFile,
):
    server = Server(name=name, url=url, username=username)
    try:
        config_file.register_server(server, overwrite=overwrite)
    except KeyError as e:
        raise click.UsageError(e) from e

    config_file.to_file()
    click.echo(f"Added {server.name} to {config_file.config_location!s}", err=True)


@register.command()
@click.pass_context
@click.argument("name")
@click.option(
    "-s", "--server", help="Name of a registered server to send to.", required=True
)
@click.option(
    "-r",
    "--remote-dir",
    help="Absolute path of directory on server.",
    type=Path,
    required=True,
)
@click.option(
    "--overwrite", help="Overwrite an existing site with this name.", is_flag=True
)
@pass_config
def site(
    ctx: click.Context,
    name: str,
    server: str,
    remote_dir: Path,
    overwrite: bool,
    config_file: ConfigFile,
):
    if not remote_dir.is_absolute():
        raise click.UsageError(
            f"{remote_dir!s}: Remote dir should be absolute (start at /)", ctx
        )

    if server not in config_file.servers:
        raise click.UsageError(f"{server}: No server registered with this name", ctx)

    site = Site(
        name=name,
        server=config_file.servers[server],
        remote_dir=remote_dir,
    )
    try:
        config_file.register_site(site, overwrite=overwrite)
    except KeyError as e:
        raise click.UsageError(e) from e

    config_file.to_file()
    click.echo(f"Added {site.name} to {config_file.config_location!s}", err=True)


@cli.command()
@click.pass_context
@click.argument(
    "source",
    type=click.Path(exists=True, readable=True, resolve_path=True, path_type=Path),
)
@click.argument("site")
@click.option(
    "--rate-limit", help="Limit transfer rate. Passed to rsync's bwlimit argument"
)
@pass_config
def send(
    ctx: click.Context,
    source: Path,
    site: str,
    rate_limit: str | None,
    config_file: ConfigFile,
) -> None:
    """Send the local file or directory SOURCE to the remote dir of the registered
    site SITE.
    """
    if site not in config_file.sites:
        raise click.UsageError(f"{site}: No site registered with this name", ctx)
    dest = config_file.sites[site].rsync_destination

    try:
        trio.run(core.send_with_progress, str(source), dest, rate_limit)
    except util.RsyncError as e:
        raise click.ClickException(str(e)) from e


if __name__ == "__main__":
    cli()
