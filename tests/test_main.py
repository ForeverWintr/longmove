from pathlib import Path

import pytest
from click.testing import CliRunner

from longmove import core
from longmove import main
from longmove import util
from longmove.config_file import ConfigFile
from longmove.config_file import Server
from longmove.config_file import Site


def test_register_server(basic_config: ConfigFile) -> None:
    runner = CliRunner(catch_exceptions=False)

    args = "register server myhost --url host.example.com --username me"
    result = runner.invoke(main.cli, args.split())

    assert result.exit_code == 0, result.output
    cf = ConfigFile.from_file(basic_config.config_location)
    assert cf.servers == {"myhost": Server("myhost", "host.example.com", "me")}


def test_register_server_existing(basic_config: ConfigFile) -> None:
    runner = CliRunner(catch_exceptions=False)

    args = "register server myhost --url host.example.com -u me"
    result = runner.invoke(main.cli, args.split())
    assert result.exit_code == 0, result.output

    # Registering the same server twice fails unless overwrite is passed.
    args = "register server myhost --url other.example.com -u me"
    result = runner.invoke(main.cli, args.split())
    assert result.exit_code == 2, result.output
    cf = ConfigFile.from_file(basic_config.config_location)
    assert cf.servers["myhost"].url == "host.example.com"

    args = "register server myhost --url other.example.com -u me --overwrite"
    result = runner.invoke(main.cli, args.split())
    assert result.exit_code == 0, result.output
    cf = ConfigFile.from_file(basic_config.config_location)
    assert cf.servers["myhost"].url == "other.example.com"


@pytest.mark.parametrize(
    "args",
    [
        "register server myhost --username me",
        "register server myhost --url host.example.com",
    ],
)
def test_register_server_missing_option(basic_config: ConfigFile, args: str) -> None:
    runner = CliRunner(catch_exceptions=False)

    result = runner.invoke(main.cli, args.split())

    assert result.exit_code == 2, result.output
    assert "Missing option" in result.output
    assert ConfigFile.from_file(basic_config.config_location).servers == {}


@pytest.fixture
def server_config(basic_config: ConfigFile) -> ConfigFile:
    """basic_config with one server, named myhost, registered."""
    basic_config.servers["myhost"] = Server("myhost", "fake_url", "me")
    basic_config.to_file()
    return basic_config


def test_register_site(tmp_path: Path, server_config: ConfigFile) -> None:
    runner = CliRunner(catch_exceptions=False)

    args = "register site test --server myhost --remote-dir /a/b/c"

    result = runner.invoke(main.cli, args.split())

    assert result.exit_code == 0, result.output
    cf = ConfigFile.from_file(server_config.config_location)
    assert cf.sites == {
        "test": Site(
            name="test",
            server=Server(name="myhost", url="fake_url", username="me"),
            remote_dir=Path("/a/b/c"),
        )
    }

    args = "register site test --server myhost --remote-dir a/b/c"

    result = runner.invoke(main.cli, args.split())
    assert result.exit_code == 2


def test_register_site_unknown_server(server_config: ConfigFile) -> None:
    runner = CliRunner(catch_exceptions=False)

    args = "register site test --server nope --remote-dir /a/b/c"
    result = runner.invoke(main.cli, args.split())

    assert result.exit_code == 2, result.output
    assert "nope" in result.output
    assert ConfigFile.from_file(server_config.config_location).sites == {}


@pytest.mark.parametrize(
    "args",
    [
        "register site test --remote-dir /a/b/c",
        "register site test --server myhost",
    ],
)
def test_register_site_missing_option(server_config: ConfigFile, args: str) -> None:
    runner = CliRunner(catch_exceptions=False)

    result = runner.invoke(main.cli, args.split())

    assert result.exit_code == 2, result.output
    assert "Missing option" in result.output
    assert ConfigFile.from_file(server_config.config_location).sites == {}


def test_register_site_existing(tmp_path: Path, server_config: ConfigFile) -> None:
    runner = CliRunner(catch_exceptions=False)

    args = "register site test --server myhost --remote-dir /a/b/c"
    result = runner.invoke(main.cli, args.split())
    assert result.exit_code == 0, result.output

    # Attempt to register the same site twice fails unless overwrite is passed.
    args = "register site test --server myhost --remote-dir /a/b/c"
    result = runner.invoke(main.cli, args.split())
    assert result.exit_code == 2, result.output

    args = "register site test --server myhost --remote-dir /a/b/c --overwrite"
    result = runner.invoke(main.cli, args.split())
    assert result.exit_code == 0, result.output


def test_config_create(basic_config: ConfigFile) -> None:
    runner = CliRunner()
    result = runner.invoke(main.cli, ["config", "create"])
    assert result.exit_code == 0

    conf = ConfigFile.from_file(basic_config.config_location)
    assert conf.version == 1

    # Make sure this works when config file doesn't exist.
    basic_config.config_location.unlink()

    result = runner.invoke(main.cli, ["config", "create"])
    assert result.exit_code == 0

    conf = ConfigFile.from_file(basic_config.config_location)
    assert conf.version == 1


def test_config_show(basic_config: ConfigFile) -> None:
    runner = CliRunner()
    result = runner.invoke(main.cli, ["config", "show"])
    assert result.exit_code == 0, result.output
    assert "version" in result.output

    # Without a config file, show fails and points at `config create`.
    basic_config.config_location.unlink()
    result = runner.invoke(main.cli, ["config", "show"])
    assert result.exit_code == 2
    assert "config create" in result.output


@pytest.fixture
def site_config(server_config: ConfigFile) -> ConfigFile:
    """server_config with one site, named mysite, on myhost registered."""
    site = Site("mysite", server_config.servers["myhost"], Path("/a/b/c"))
    server_config.register_site(site)
    server_config.to_file()
    return server_config


def test_send(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, site_config: ConfigFile
) -> None:
    """send passes the site's rsync destination to the transfer."""
    calls = []

    async def fake_send(*args: object) -> None:
        calls.append(args)

    monkeypatch.setattr(core, "send_with_progress", fake_send)

    file = tmp_path / "test.txt"
    file.write_text("")

    runner = CliRunner(catch_exceptions=False)
    result = runner.invoke(main.cli, ["send", str(file), "mysite"])

    assert result.exit_code == 0, result.output
    assert calls == [(str(file.resolve()), "me@fake_url:/a/b/c/", None)]


def test_send_integration(source_files: Path, local_site_config: ConfigFile) -> None:
    """Send a directory with a real rsync, to a site that is actually local (see
    the local_site_config fixture)."""
    remote_dir = local_site_config.sites["local"].remote_dir

    runner = CliRunner(catch_exceptions=False)
    result = runner.invoke(main.cli, ["send", str(source_files), "local"])

    assert result.exit_code == 0, result.output
    copied = remote_dir / source_files.name
    assert sorted(p.name for p in copied.iterdir()) == sorted(
        p.name for p in source_files.iterdir()
    )
    for f in source_files.iterdir():
        assert (copied / f.name).read_text() == f.read_text()


def test_send_unknown_site(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, site_config: ConfigFile
) -> None:
    async def fake_send(*args: object) -> None:
        raise AssertionError("should not be called")

    monkeypatch.setattr(core, "send_with_progress", fake_send)

    file = tmp_path / "test.txt"
    file.write_text("")

    runner = CliRunner(catch_exceptions=False)
    result = runner.invoke(main.cli, ["send", str(file), "nope"])

    assert result.exit_code == 2, result.output
    assert "nope" in result.output


def test_send_surfaces_rsync_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, site_config: ConfigFile
) -> None:
    """An RsyncError from the transfer is reported as a clean CLI error, not a
    traceback."""

    async def boom(*args: object, **kwargs: object) -> None:
        raise util.RsyncError("descriptive msg")

    monkeypatch.setattr(core, "send_with_progress", boom)

    file = tmp_path / "test.txt"
    file.write_text("")

    runner = CliRunner()
    result = runner.invoke(main.cli, ["send", str(file), "mysite"])

    assert result.exit_code != 0
    assert "descriptive msg" in result.output
