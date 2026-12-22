"""Two file tools called in one turn must see one store.

Seen on `openai:gpt-5.1` in 0.5.0's pre-release run: the model called
`write_file` and `read_file` together, both found no store yet, each made its
own temporary directory, and the step failed with `Path: .../notes.txt outside
root directory: ...`. `ToolNode` runs parallel tool calls on threads.
"""

from __future__ import annotations

import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from typing import Any

import pytest

from openstategraph.abc import deep_tier_offload


def test_every_concurrent_first_call_gets_the_same_root(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    make = tempfile.mkdtemp

    def slow(*args: Any, **kwargs: Any) -> str:
        time.sleep(0.05)  # holds the window open so the race cannot hide
        return make(*args, dir=tmp_path, **kwargs)

    monkeypatch.setattr(deep_tier_offload.tempfile, "mkdtemp", slow)
    start = Barrier(8)

    def first_call(_: int) -> Path:
        start.wait()
        return deep_tier_offload._disclosure_root(tmp_path / "a-package")

    with ThreadPoolExecutor(8) as pool:
        roots = set(pool.map(first_call, range(8)))

    assert len(roots) == 1
    assert len(list(tmp_path.glob("osg-disclosure-*"))) == 1
