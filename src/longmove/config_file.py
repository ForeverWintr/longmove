from __future__ import annotations

import dataclasses
import functools
import typing as tp
from dataclasses import field
from importlib import metadata
from pathlib import Path

import platformdirs
import tomlkit


@functools.cache
def get_default_config_path() -> Path:
    dist = metadata.distribution("longmove")
    base = platformdirs.user_config_path(appname=dist.name)
    return base / "longmove.toml"


@dataclasses.dataclass(frozen=True)
class Server:
    url: str
    username: str

    @classmethod
    def from_serializable_dict(cls, d: tp.Mapping[str, str]) -> tp.Self:
        return cls(url=d["url"], username=d["username"])

    def to_serializable_dict(self) -> dict[str, str]:
        return {"url": self.url, "username": self.username}


@dataclasses.dataclass(frozen=True)
class Site:
    name: str
    server: Server
    remote_dir: Path

    @classmethod
    def from_serializable_dict(cls, d: tp.Mapping[str, tp.Any]) -> tp.Self:
        return cls(
            name=d["name"],
            server=Server.from_serializable_dict(d["server"]),
            remote_dir=Path(d["remote_dir"]),
        )

    def to_serializable_dict(self) -> dict[str, tp.Any]:
        return {
            "name": self.name,
            "server": self.server.to_serializable_dict(),
            "remote_dir": str(self.remote_dir),
        }


@dataclasses.dataclass(frozen=True, kw_only=True)
class ConfigFile:
    config_location: Path
    version: int = 1
    sites: dict[str, Site] = field(default_factory=dict)

    @classmethod
    def from_toml(cls, toml: str, config_location: Path) -> tp.Self:
        d = dict(tomlkit.parse(toml))
        d["config_location"] = config_location
        # Although d['sites'] appears to be a dict, it is actually a toml table object.
        sites = dict(d["sites"])
        d["sites"] = {k: Site.from_serializable_dict(v) for k, v in sites.items()}
        return cls(**d)

    @classmethod
    def from_file(cls, f: Path) -> tp.Self:
        return cls.from_toml(f.read_text(), config_location=f)

    def to_toml(self) -> str:
        d = {
            "version": self.version,
            "sites": {k: v.to_serializable_dict() for k, v in self.sites.items()},
        }
        return tomlkit.dumps(d)

    def to_file(self) -> None:
        self.config_location.write_text(self.to_toml())

    def register_site(self, site: Site, overwrite: bool = False) -> None:
        """Add the given site to the config"""
        if not overwrite and site.name in self.sites:
            raise KeyError(f"{site.name} already exists. Pass overwrite to overwrite")
        self.sites[site.name] = site
