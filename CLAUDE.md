# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

`longmove` is a CLI tool (`lm`) for moving/retrieving files to and from remote
destinations. It wraps `rsync`, parsing its `--progress` output to drive a
`rich` progress bar. Async I/O is built on `trio`.

## Commands

Dependency management is via [uv](https://github.com/astral-sh/uv).

```bash
uv sync                          # create .venv and install deps + dev group
uv run lm                        # run the CLI
uv run lm send SOURCE SITE       # send a local file/dir to a registered site
uv run pytest                    # run the test suite
uv run pytest tests/test_core.py::test_rsync_copy   # run a single test
uv run ruff check                # lint
uv run ruff format               # format
```

Pre-commit runs ruff (import-sort, lint, format) — see `.pre-commit-config.yaml`.

## Architecture

The dependency flow is `main.py` (CLI) → `core.py` (transfer engine) →
`util.py` / `config_file.py` (support).

- **`main.py`** — the `click` command group `cli`. Subcommands: `config create`
  / `config show` (create or print the config file), `register server` /
  `register site` (add a named server, or a site on a registered server, to the
  config), `offload` (WIP — raises `NotImplementedError`), and `send` (the
  working transfer path: looks up a site and calls
  `trio.run(core.send_with_progress, ...)` with its `rsync_destination`).
  - `--config-file` is an option on the root `cli` group only (so it goes before
    the subcommand: `lm --config-file X config show`). `cli` stores the path on
    `ctx.obj`, which subcommand contexts inherit.
  - Commands that need an existing config use the `@pass_config` decorator,
    which loads it via `util.LongmoveConfig` and passes it as the `config_file`
    kwarg. `config create` takes the bare path via `@click.pass_obj` instead,
    since the file may not exist yet.
  - `-h` works as well as `--help` (`CONTEXT_SETTINGS` on `cli`, inherited by
    all subcommands).

- **`core.py`** — the rsync engine, fully async under trio.
  - `ProgressData` is a frozen dataclass whose `_LINE_PATTERN` regex parses one
    line of rsync progress output (bytes/pct/speed/ETA and the optional
    `xfr#…, to-chk=…/…` transfer summary). `to-chk` vs `ir-chk` distinguishes a
    known total from an in-progress incremental scan (`total_known`).
  - `rsync_copy` builds the rsync command, launches it via `trio.run_process`
    inside a nursery, and is an **async generator** yielding `ProgressData`.
  - `send_with_progress` consumes that generator to update the `rich` progress bar.

- **`util.py`** — `click.ParamType` subclasses (`LocalPath`, `LongmoveConfig`)
  that validate/convert CLI arguments; `configure_logging` (rich handler,
  `-v` bumps to DEBUG); and `gen_lines`, an async generator that splits a trio
  byte stream into lines on `\r`/`\n` (rsync uses `\r` for progress updates).

- **`config_file.py`** — `ConfigFile`, a frozen dataclass serialized to TOML via
  `tomlkit`. Default location comes from `platformdirs.user_config_path`. The
  `LONGMOVE_CONFIG` env var (see `constants.py`) overrides the config path.
  - `Server` (name, url, username) and `Site` (name, server, remote_dir) are
    frozen dataclasses with `from_serializable_dict` / `to_serializable_dict`.
  - Servers live in their own `[servers.<name>]` tables and sites in
    `[sites.<name>]`. The table key is the only place the name is stored, so
    `to_serializable_dict` omits it and `from_serializable_dict` takes it as a
    separate argument. A site's table stores only its server's name; `from_toml`
    loads servers first and resolves each site's server name to the shared
    `Server` object, so `Site.from_serializable_dict` also takes the servers
    mapping.
  - `register_server` / `register_site` add entries (raising `KeyError` on a
    duplicate name unless `overwrite`). `register_site` requires the site's
    server to be registered; overwriting a server updates sites that use it.

## Testing notes

- `pytest-trio` runs with `trio_mode = true` (see `pyproject.toml`), so async
  test functions and fixtures need no decorator.
- `tests/conftest.py` provides fixtures: `basic_config` (writes a config and
  points `LONGMOVE_CONFIG` at it), `source_files` / `source_files_big` (real
  files for exercising rsync), and `trio_path`.
- `test_rsync_copy` shells out to a real `rsync`, so it must be installed.
- CLI commands are tested with `click.testing.CliRunner`.
