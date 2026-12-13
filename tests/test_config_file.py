from pathlib import Path

import pytest

from longmove import config_file

SERVER = config_file.Server("myhost", "host.example.com", "user")
SERVER_DICT = {"url": "host.example.com", "username": "user"}
SERVERS = {"myhost": SERVER}
SITE_DICT = {"server": "myhost", "remote_dir": "/data/files"}


def test_server_from_serializable_dict() -> None:
    server = config_file.Server.from_serializable_dict("myhost", SERVER_DICT)

    assert server == SERVER


@pytest.mark.parametrize("missing", ["url", "username"])
def test_server_from_serializable_dict_missing_key(missing: str) -> None:
    d = dict(SERVER_DICT)
    del d[missing]

    with pytest.raises(KeyError, match=missing):
        config_file.Server.from_serializable_dict("myhost", d)


def test_server_to_serializable_dict() -> None:
    d = SERVER.to_serializable_dict()

    assert d == SERVER_DICT
    assert all(isinstance(v, str) for v in d.values())


def test_server_serializable_dict_round_trip() -> None:
    assert (
        config_file.Server.from_serializable_dict(
            SERVER.name, SERVER.to_serializable_dict()
        )
        == SERVER
    )


def test_site_from_serializable_dict() -> None:
    site = config_file.Site.from_serializable_dict("mysite", SITE_DICT, SERVERS)

    assert site == config_file.Site("mysite", SERVER, Path("/data/files"))
    assert isinstance(site.remote_dir, Path)


@pytest.mark.parametrize("missing", ["server", "remote_dir"])
def test_site_from_serializable_dict_missing_key(missing: str) -> None:
    d = dict(SITE_DICT)
    del d[missing]

    with pytest.raises(KeyError, match=missing):
        config_file.Site.from_serializable_dict("mysite", d, SERVERS)


def test_site_from_serializable_dict_unknown_server() -> None:
    d = dict(SITE_DICT, server="nope")

    with pytest.raises(KeyError, match="nope"):
        config_file.Site.from_serializable_dict("mysite", d, SERVERS)


def test_site_rsync_destination() -> None:
    site = config_file.Site("mysite", SERVER, Path("/data/files"))

    assert site.rsync_destination == "user@host.example.com:/data/files/"


def test_site_to_serializable_dict() -> None:
    site = config_file.Site("mysite", SERVER, Path("/data/files"))

    d = site.to_serializable_dict()

    assert d == SITE_DICT
    assert all(isinstance(v, str) for v in d.values())


def test_site_serializable_dict_round_trip() -> None:
    site = config_file.Site("mysite", SERVER, Path("relative/dir"))

    assert (
        config_file.Site.from_serializable_dict(
            site.name, site.to_serializable_dict(), SERVERS
        )
        == site
    )


def test_to_from_toml(tmp_path: Path) -> None:
    out = tmp_path / "config.toml"
    server2 = config_file.Server("host2", "url2", "user2")
    c = config_file.ConfigFile(
        config_location=out,
        servers={"myhost": SERVER, "host2": server2},
        sites={
            "1": config_file.Site("1", SERVER, Path("dir")),
            "2": config_file.Site("2", server2, Path("dir2")),
            "3": config_file.Site("3", SERVER, Path("dir3")),
        },
    )

    c.to_file()

    c2 = config_file.ConfigFile.from_file(out)
    assert c == c2
    # Sites sharing a server share the same Server object after loading.
    assert c2.sites["1"].server is c2.sites["3"].server is c2.servers["myhost"]


def test_from_toml_names_from_table_keys(tmp_path: Path) -> None:
    toml = """version = 1

[servers.myhost]
url = "host.example.com"
username = "user"

[sites.mysite]
server = "myhost"
remote_dir = "/data/files"
"""

    c = config_file.ConfigFile.from_toml(toml, config_location=tmp_path / "c.toml")

    assert c.servers == SERVERS
    assert c.sites == {
        "mysite": config_file.Site("mysite", SERVER, Path("/data/files"))
    }


def test_register_site(tmp_path: Path) -> None:
    c = config_file.ConfigFile(config_location=tmp_path / "c.toml", servers=SERVERS)
    site = config_file.Site("mysite", SERVER, Path("/data"))

    c.register_site(site)

    assert c.sites == {"mysite": site}


def test_register_site_unregistered_server(tmp_path: Path) -> None:
    c = config_file.ConfigFile(config_location=tmp_path / "c.toml", servers=SERVERS)
    other = config_file.Server("other", "url", "user")

    with pytest.raises(KeyError, match="other"):
        c.register_site(config_file.Site("mysite", other, Path("/data")))
    assert c.sites == {}


def test_register_server(tmp_path: Path) -> None:
    c = config_file.ConfigFile(config_location=tmp_path / "c.toml")

    c.register_server(SERVER)

    assert c.servers == {"myhost": SERVER}

    with pytest.raises(KeyError, match="myhost"):
        c.register_server(config_file.Server("myhost", "url2", "user2"))
    assert c.servers == {"myhost": SERVER}


def test_register_server_overwrite_updates_sites(tmp_path: Path) -> None:
    other = config_file.Server("other", "url", "user")
    c = config_file.ConfigFile(
        config_location=tmp_path / "c.toml",
        servers={"myhost": SERVER, "other": other},
        sites={
            "a": config_file.Site("a", SERVER, Path("/a")),
            "b": config_file.Site("b", other, Path("/b")),
        },
    )
    new = config_file.Server("myhost", "newurl", "newuser")

    c.register_server(new, overwrite=True)

    assert c.servers["myhost"] == new
    assert c.sites["a"] == config_file.Site("a", new, Path("/a"))
    assert c.sites["b"] == config_file.Site("b", other, Path("/b"))
