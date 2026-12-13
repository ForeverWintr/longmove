from pathlib import Path

import pytest

from longmove import config_file

SERVER = config_file.Server("host.example.com", "user")
SERVER_DICT = {"url": "host.example.com", "username": "user"}


def test_server_from_serializable_dict() -> None:
    server = config_file.Server.from_serializable_dict(SERVER_DICT)

    assert server == SERVER


@pytest.mark.parametrize("missing", ["url", "username"])
def test_server_from_serializable_dict_missing_key(missing: str) -> None:
    d = dict(SERVER_DICT)
    del d[missing]

    with pytest.raises(KeyError, match=missing):
        config_file.Server.from_serializable_dict(d)


def test_server_to_serializable_dict() -> None:
    d = SERVER.to_serializable_dict()

    assert d == SERVER_DICT
    assert all(isinstance(v, str) for v in d.values())


def test_server_serializable_dict_round_trip() -> None:
    assert (
        config_file.Server.from_serializable_dict(SERVER.to_serializable_dict())
        == SERVER
    )


def test_site_from_serializable_dict() -> None:
    d = {"name": "mysite", "server": SERVER_DICT, "remote_dir": "/data/files"}

    site = config_file.Site.from_serializable_dict(d)

    assert site == config_file.Site("mysite", SERVER, Path("/data/files"))
    assert isinstance(site.server, config_file.Server)
    assert isinstance(site.remote_dir, Path)


@pytest.mark.parametrize("missing", ["name", "server", "remote_dir"])
def test_site_from_serializable_dict_missing_key(missing: str) -> None:
    d = {"name": "mysite", "server": SERVER_DICT, "remote_dir": "/data/files"}
    del d[missing]

    with pytest.raises(KeyError, match=missing):
        config_file.Site.from_serializable_dict(d)


def test_site_to_serializable_dict() -> None:
    site = config_file.Site("mysite", SERVER, Path("/data/files"))

    d = site.to_serializable_dict()

    assert d == {
        "name": "mysite",
        "server": SERVER_DICT,
        "remote_dir": "/data/files",
    }


def test_site_serializable_dict_round_trip() -> None:
    site = config_file.Site("mysite", SERVER, Path("relative/dir"))

    assert config_file.Site.from_serializable_dict(site.to_serializable_dict()) == site


def test_to_from_toml(tmp_path: Path) -> None:
    out = tmp_path / "config.toml"
    c = config_file.ConfigFile(
        config_location=out,
        sites={
            "1": config_file.Site("1", SERVER, Path("dir")),
            "2": config_file.Site(
                "2", config_file.Server("url2", "user2"), Path("dir2")
            ),
        },
    )

    c.to_file()

    c2 = config_file.ConfigFile.from_file(out)
    assert c == c2
