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
    name: str
    url: str
    username: str

    @classmethod
    def from_serializable_dict(cls, name: str, d: tp.Mapping[str, str]) -> tp.Self:
        """Build a Server from its serialized form. The name isn't part of the
        serialized form (it's the key of the server's table), so is passed
        separately."""
        return cls(name=name, url=d["url"], username=d["username"])

    def to_serializable_dict(self) -> dict[str, str]:
        """Serialize, excluding the name."""
        return {"url": self.url, "username": self.username}


@dataclasses.dataclass(frozen=True)
class Site:
    name: str
    server: Server
    remote_dir: Path

    @classmethod
    def from_serializable_dict(
        cls, name: str, d: tp.Mapping[str, str], servers: tp.Mapping[str, Server]
    ) -> tp.Self:
        """Build a Site from its serialized form. The name isn't part of the
        serialized form (it's the key of the site's table), so is passed separately.
        The serialized form refers to its server by name, which is looked up in
        servers."""
        server_name = d["server"]
        if server_name not in servers:
            raise KeyError(f"Site {name} refers to unknown server {server_name}")
        return cls(
            name=name,
            server=servers[server_name],
            remote_dir=Path(d["remote_dir"]),
        )

    @property
    def rsync_destination(self) -> str:
        """The site's remote dir as an rsync destination, e.g.
        user@host:/path/to/dir/. The trailing slash makes rsync copy into the
        directory."""
        return f"{self.server.username}@{self.server.url}:{self.remote_dir}/"

    def to_serializable_dict(self) -> dict[str, str]:
        """Serialize, excluding the name."""
        return {
            "server": self.server.name,
            "remote_dir": str(self.remote_dir),
        }


@dataclasses.dataclass(frozen=True, kw_only=True)
class ConfigFile:
    config_location: Path
    version: int = 1
    servers: dict[str, Server] = field(default_factory=dict)
    sites: dict[str, Site] = field(default_factory=dict)

    @classmethod
    def from_toml(cls, toml: str, config_location: Path) -> tp.Self:
        d = dict(tomlkit.parse(toml))
        d["config_location"] = config_location
        # Although d['servers'] and d['sites'] appear to be dicts, they are actually
        # toml table objects.
        servers = {
            k: Server.from_serializable_dict(k, v)
            for k, v in dict(d.get("servers", {})).items()
        }
        d["servers"] = servers
        d["sites"] = {
            k: Site.from_serializable_dict(k, v, servers)
            for k, v in dict(d.get("sites", {})).items()
        }
        return cls(**d)

    @classmethod
    def from_file(cls, f: Path) -> tp.Self:
        return cls.from_toml(f.read_text(), config_location=f)

    def to_toml(self) -> str:
        d = {
            "version": self.version,
            "servers": {k: v.to_serializable_dict() for k, v in self.servers.items()},
            "sites": {k: v.to_serializable_dict() for k, v in self.sites.items()},
        }
        return tomlkit.dumps(d)

    def to_file(self) -> None:
        self.config_location.write_text(self.to_toml())

    def register_server(self, server: Server, overwrite: bool = False) -> None:
        """Add the given server to the config. When overwriting an existing server,
        sites that use it are updated to refer to the new one."""
        if not overwrite and server.name in self.servers:
            raise KeyError(f"{server.name} already exists. Pass overwrite to overwrite")

        self.servers[server.name] = server
        for name, site in self.sites.items():
            if site.server.name == server.name:
                self.sites[name] = dataclasses.replace(site, server=server)

    def register_site(self, site: Site, overwrite: bool = False) -> None:
        """Add the given site to the config"""
        if not overwrite and site.name in self.sites:
            raise KeyError(f"{site.name} already exists. Pass overwrite to overwrite")

        if self.servers.get(site.server.name) != site.server:
            raise KeyError(f"Server {site.server.name} is not registered")

        self.sites[site.name] = site
