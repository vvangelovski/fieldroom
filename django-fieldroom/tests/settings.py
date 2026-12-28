"""The tests use the example project, so that the example is known to work."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "examples/inspections-server"))

from project.settings import *  # noqa: E402, F403
