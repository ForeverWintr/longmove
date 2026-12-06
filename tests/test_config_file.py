from pathlib import Path

from longmove import config_file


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
