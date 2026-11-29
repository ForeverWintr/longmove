import functools
import subprocess
from pathlib import Path

import pytest
import trio
from rich.console import Console
from rich.progress import BarColumn

from longmove import core


async def test_rsync_copy(trio_path: trio.Path, source_files: Path):
    tgt = trio_path / "target"
    source_files = trio.Path(source_files)

    assert not await tgt.exists()
    async for out in core.rsync_copy(f"{source_files}/", str(tgt), rate_limit="100"):
        assert isinstance(out, core.ProgressData)

    assert await tgt.exists()
    for f in await source_files.iterdir():
        t = tgt / f.relative_to(source_files)

        assert await t.exists()
        fs = await f.stat()
        fts = await t.stat()
        assert (fs.st_size, fs.st_mtime) == (fts.st_size, fts.st_mtime)


def test_progress_from_rsync_line():
    P = core.ProgressData

    fn = "test"

    line_to_expected = {
        "100  25%    0.00kB/s    0:00:00": P(
            file_path=fn,
            bytes_=100,
            pct=25,
            speed="0.00kB/s",
            time_remaining="0:00:00",
            transfer_num=None,
            to_send=None,
            total=None,
            total_known=False,
        ),
        "100  25%    0.00kB/s    0:00:00 (xfr#1, to-chk=3/5)": P(
            file_path=fn,
            bytes_=100,
            pct=25,
            speed="0.00kB/s",
            time_remaining="0:00:00",
            transfer_num=1,
            to_send=3,
            total=5,
            total_known=True,
        ),
        "200  50%   97.66kB/s    0:00:00 (xfr#2, to-chk=2/5)": P(
            file_path=fn,
            bytes_=200,
            pct=50,
            speed="97.66kB/s",
            time_remaining="0:00:00",
            transfer_num=2,
            to_send=2,
            total=5,
            total_known=True,
        ),
        "3,356,292,837  99%  148.37MB/s    0:00:21 (xfr#28130, ir-chk=1292/33839)": P(
            file_path=fn,
            bytes_=3_356_292_837,
            pct=99,
            speed="148.37MB/s",
            time_remaining="0:00:21",
            transfer_num=28130,
            to_send=1292,
            total=33839,
            total_known=False,
        ),
        # Newer rsync (e.g. 3.5.2) appends a "B" suffix to the byte count.
        "\r         32,768B   0%       0B/s    0:00:00  \r": P(
            file_path=fn,
            bytes_=32_768,
            pct=0,
            speed="0B/s",
            time_remaining="0:00:00",
            transfer_num=None,
            to_send=None,
            total=None,
            total_known=False,
        ),
        "1,238,099B 100%    150KB/s    0:00:08  (xfr#5, to-chk=169/396)": P(
            file_path=fn,
            bytes_=1_238_099,
            pct=100,
            speed="150KB/s",
            time_remaining="0:00:08",
            transfer_num=5,
            to_send=169,
            total=396,
            total_known=True,
        ),
    }

    for line, expected in line_to_expected.items():
        result = P.from_rsync_line(fn, line)
        assert result == expected

    # Test invalid lines for coverage sake.
    with pytest.raises(ValueError):
        P.from_rsync_line("", "badline")


def test_send_with_progress(
    tmp_path: Path,
    source_files: Path,
    capsys: pytest.CaptureFixture,
):
    out_dir = tmp_path / "output"
    trio.run(core.send_with_progress, str(source_files), f"{out_dir}")
    out, err = capsys.readouterr()
    assert not err


async def test_progress_data_gen_from_rsync_process() -> None:
    test_output = Path(__file__).parent / "progress_output.txt"

    runner = functools.partial(
        trio.run_process,
        command=["cat", str(test_output)],
        stdout=subprocess.PIPE,
    )
    result = []
    async with trio.open_nursery() as n:
        p = await n.start(runner)
        async for r in core.ProgressData.gen_from_rsync_process(p):
            result.append(r)

    assert result[0] == core.ProgressData(
        file_path=".gitignore",
        bytes_=4526,
        pct=100,
        speed="0.00kB/s",
        time_remaining="0:00:00",
        transfer_num=1,
        to_send=1022,
        total=1024,
        total_known=False,
    )
    assert result[-1] == core.ProgressData(
        file_path="tests/__pycache__/test_util.cpython-313-pytest-8.4.1.pyc",
        bytes_=13026,
        pct=100,
        speed="33.39kB/s",
        time_remaining="0:00:00",
        transfer_num=2279,
        to_send=0,
        total=2694,
        total_known=True,
    )


async def test_render_progress() -> None:
    test_output = Path(__file__).parent / "progress_output.txt"

    runner = functools.partial(
        trio.run_process,
        command=["cat", str(test_output)],
        stdout=subprocess.PIPE,
    )

    ui = core._build_progress()
    with ui:
        async with trio.open_nursery() as n:
            p = await n.start(runner)
            await core.render_progress(ui, core.ProgressData.gen_from_rsync_process(p))

    overall, current = ui.tasks

    # The saved output ends with to-chk=0/2694, so the overall bar finishes at
    # all 2694 files and the current-file bar at 100% of the last file.
    assert overall.total == 2694
    assert overall.completed == 2694
    assert current.total == 100
    assert current.completed == 100
    # Only the basename is shown; it fits under the width cap so it is untouched.
    assert current.description == "test_util.cpython-313-pytest-8.4.1.pyc"


def test_bar_width_is_fraction_of_console() -> None:
    console = Console(width=100)
    ui = core._build_progress(name_ratio=2, bar_ratio=3, console=console)

    bar_col = ui.columns[1]
    assert isinstance(bar_col, BarColumn)
    # bar_ratio / (name_ratio + bar_ratio) == 0.6 of the terminal width.
    assert bar_col.bar_width == 60


def test_name_column_truncates() -> None:
    console = Console(width=100)
    ui = core._build_progress(console=console)
    long_name = "x" * 60
    ui.add_task(long_name, total=100, completed=10)

    # The bar takes 60 cols, leaving a narrow name column, so a 60-char name
    # cannot fit and is truncated with an ellipsis.
    with console.capture() as cap:
        console.print(ui.make_tasks_table(ui.tasks))
    out = cap.get()

    assert "…" in out
    assert long_name not in out
