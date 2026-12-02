"""core.run_streaming: streaming, exit codes, and cancelling the whole process tree (real subprocesses)."""
from __future__ import annotations

import os
import sys
import textwrap
import time

import pytest

from yld_toolkit import core

pytestmark = pytest.mark.skipif(os.name == "nt", reason="process-group checks use POSIX signals")


def _script(tmp_path, body: str):
    p = tmp_path / "job.py"
    p.write_text(textwrap.dedent(body))
    return [sys.executable, str(p)]


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    # a zombie still answers kill(0); treat it as gone
    try:
        with open(f"/proc/{pid}/stat") as fh:
            return fh.read().split()[2] != "Z"
    except FileNotFoundError:
        return False


def test_streams_lines_and_returns_exit_code(tmp_path):
    cmd = _script(tmp_path, """
        import sys
        print("first")
        print("ünïcode ✓")
        sys.exit(3)
    """)
    lines = []
    assert core.run_streaming(cmd, tmp_path, lines.append, lambda: False) == 3
    assert lines == ["first", "ünïcode ✓"]


def test_lines_arrive_while_the_process_is_still_running(tmp_path):
    """PYTHONUNBUFFERED reaches the child: the first line is seen long before the child exits."""
    cmd = _script(tmp_path, """
        import time
        print("started")
        time.sleep(3)
    """)
    seen = {}
    t0 = time.monotonic()
    core.run_streaming(cmd, tmp_path, lambda line: seen.setdefault(line, time.monotonic() - t0), lambda: False)
    assert seen["started"] < 2.0


def test_cancel_during_a_silent_step_kills_the_whole_tree(tmp_path):
    """The pipeline starts stage scripts; cancelling must stop those grandchildren too, without waiting
    for another line of output."""
    pidfile = tmp_path / "grandchild.pid"
    cmd = _script(tmp_path, f"""
        import subprocess, sys, time
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
        open({str(pidfile)!r}, "w").write(str(child.pid))
        print("stage started", flush=True)
        time.sleep(120)   # silent, like model training
    """)
    t0 = time.monotonic()
    lines = []

    def cancel():
        return bool(lines) and time.monotonic() - t0 > 1.0

    with pytest.raises(core.Cancelled):
        core.run_streaming(cmd, tmp_path, lines.append, cancel, grace=3)
    assert time.monotonic() - t0 < 10
    grandchild = int(pidfile.read_text())
    deadline = time.monotonic() + 5
    while _alive(grandchild) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not _alive(grandchild)


def test_sigterm_ignoring_child_is_killed_after_grace(tmp_path):
    cmd = _script(tmp_path, """
        import signal, time
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        print("ready", flush=True)
        time.sleep(120)
    """)
    lines = []
    t0 = time.monotonic()
    with pytest.raises(core.Cancelled):
        core.run_streaming(cmd, tmp_path, lines.append, lambda: bool(lines), grace=1)
    assert time.monotonic() - t0 < 8
