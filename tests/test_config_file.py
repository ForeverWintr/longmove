from pathlib import Path

import pytest

from longmove import config_file


def test_site_from_serializable_dict() -> None:
    d = {"name": "mysite", "server_url": "user@host", "remote_dir": "/data/files"}

    site = config_file.Site.from_serializable_dict(d)

    assert site == config_file.Site("mysite", "user@host", Path("/data/files"))
    assert isinstance(site.remote_dir, Path)


@pytest.mark.parametrize("missing", ["name", "server_url", "remote_dir"])
def test_site_from_serializable_dict_missing_key(missing: str) -> None:
    d = {"name": "mysite", "server_url": "user@host", "remote_dir": "/data/files"}
    del d[missing]

    with pytest.raises(KeyError, match=missing):
        config_file.Site.from_serializable_dict(d)


def test_site_to_serializable_dict() -> None:
    site = config_file.Site("mysite", "user@host", Path("/data/files"))

    d = site.to_serializable_dict()

    assert d == {
        "name": "mysite",
        "server_url": "user@host",
        "remote_dir": "/data/files",
    }
    assert all(isinstance(v, str) for v in d.values())


def test_site_serializable_dict_round_trip() -> None:
    site = config_file.Site("mysite", "user@host", Path("relative/dir"))

    assert config_file.Site.from_serializable_dict(site.to_serializable_dict()) == site


def test_to_from_toml(tmp_path: Path) -> None:
    out = tmp_path / "config.toml"
    c = config_file.ConfigFile(
        config_location=out,
        sites={
            "1": config_file.Site("1", "url", Path("dir")),
            "2": config_file.Site("2", "ur2l", Path("dir2")),
        },
    )

    c.to_file()

    c2 = config_file.ConfigFile.from_file(out)
    assert c == c2
