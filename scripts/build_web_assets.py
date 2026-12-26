"""Prepare what the website needs from the engine: the wheel it runs and the campus drawing.

python scripts/build_web_assets.py
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "engine"))

from accesspath.places import campus  # noqa: E402
from accesspath.routing import route  # noqa: E402

PUBLIC = ROOT / "frontend/public/engine"


def main() -> None:
    PUBLIC.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        command = [sys.executable, "-m", "pip", "wheel", "-q", str(ROOT), "--no-deps", "-w", tmp]
        subprocess.run(command, check=True)  # noqa: S603
        shutil.copy(next(Path(tmp).glob("*.whl")), PUBLIC / "accesspath.whl")
    shutil.rmtree(ROOT / "build", ignore_errors=True)
    drawing = {
        "outlines": [[b["name"], b["outline"]] for b in campus()["buildings"]],
        "route": route("building:low-library").line,
    }
    (ROOT / "frontend/lib/campus.json").write_text(json.dumps(drawing, separators=(",", ":")))
    print("wheel", (PUBLIC / "accesspath.whl").stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
