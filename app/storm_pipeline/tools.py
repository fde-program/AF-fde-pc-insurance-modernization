"""The client's storm tools (tools/storm/) imported as they are, never edited.

They are single-file scripts that expect their folder on sys.path, so this puts it there once.
"""

from __future__ import annotations

import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parents[2] / "tools" / "storm"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import job_runner  # noqa: E402
import report  # noqa: E402
import storage  # noqa: E402

__all__ = ["job_runner", "report", "storage", "TOOLS_DIR"]
