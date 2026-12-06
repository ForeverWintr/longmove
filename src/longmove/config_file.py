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
class Site:
    name: str
    server_url: str
    server_dir: Path


@dataclasses.dataclass(frozen=True, kw_only=True)
class ConfigFile:
    config_location: Path = field(default_factory=get_default_config_path)
    version: int = 1
    sites: list[Site] = field(default_factory=list)

    @classmethod
    def from_toml(cls, toml: str, config_location: Path) -> tp.Self:
        d = dict(tomlkit.parse(toml))
        d["config_location"] = config_location
        return cls(**d)

    @classmethod
    def from_file(cls, f: Path) -> tp.Self:
        return cls.from_toml(f.read_text(), config_location=f)

    def to_toml(self) -> str:
        d = dataclasses.asdict(self)
        d.pop("config_location")
        return tomlkit.dumps(d)

    def to_file(self) -> None:
        self.config_location.write_text(self.to_toml())

    def register(self, fp: Path) -> Path:
        """Add the given fp to the list of files to offload to remote. Return the
        relative path to the remote file, from `remote_root`"""
        relative_path = fp.relative_to(fp.root)
        self.path_map.append((fp, relative_path))
        return relative_path
