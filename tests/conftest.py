from pathlib import Path

import pytest
import trio

from longmove import constants
from longmove.config_file import ConfigFile
from longmove.config_file import Server
from longmove.config_file import Site


@pytest.fixture
def basic_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ConfigFile:
    """Creates a basic config file, and both returns it and sets it in ENV so that cli
    methods use it automatically."""

    fp = tmp_path / "longmove.toml"
    c = ConfigFile(config_location=fp)
    c.to_file()
    monkeypatch.setenv(constants.CONFIG_ENV_VAR, fp)
    return c


@pytest.fixture
async def trio_path(tmp_path: Path) -> trio.Path:
    return trio.Path(tmp_path)


@pytest.fixture
def source_files(tmp_path: Path) -> Path:
    root = tmp_path / "root"
    root.mkdir()
    for char in "abcd":
        f = root / f"{char}.txt"
        f.write_text(char * 100)
    return root


@pytest.fixture
def source_files_big(tmp_path: Path) -> Path:
    root = tmp_path / "root_big"
    root.mkdir()
    for char in "abcd":
        f = root / f"{char}.txt"
        f.write_text(char * 1_000_000)
    return root


@pytest.fixture
def local_site_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, basic_config: ConfigFile
) -> ConfigFile:
    """basic_config with a site, named local, whose transfers actually land in a
    local directory (tmp_path / "remote").

    rsync reaches a remote host through the command in RSYNC_RSH (ssh by default),
    running `$RSYNC_RSH [-l user] host rsync --server ...`. This points RSYNC_RSH
    at a stand-in for ssh that drops the user and host and runs the remote command
    locally. Like ssh, it joins the command into one string for a shell to parse.
    """
    fake_ssh = tmp_path / "fake_ssh"
    fake_ssh.write_text(
        '#!/bin/sh\nif [ "$1" = "-l" ]; then shift 2; fi\nshift\nexec sh -c "$*"\n'
    )
    fake_ssh.chmod(0o755)
    monkeypatch.setenv("RSYNC_RSH", str(fake_ssh))

    remote_dir = tmp_path / "remote"
    remote_dir.mkdir()
    server = Server("localserver", "fakehost", "fakeuser")
    basic_config.register_server(server)
    basic_config.register_site(Site("local", server, remote_dir))
    basic_config.to_file()
    return basic_config
