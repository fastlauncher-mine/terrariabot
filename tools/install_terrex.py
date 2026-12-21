"""Install the Terrex upstream source with corrected setuptools package discovery.

Terrex 2.0.1's published wheel metadata currently discovers packages relative to
its inner source directory, which omits the top-level 'terrex' package. We patch
only the local build copy; no upstream files or user's installation are changed.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / ".build"
SOURCE = BUILD / "terrex"


def main() -> None:
    BUILD.mkdir(exist_ok=True)
    if SOURCE.exists():
        shutil.rmtree(SOURCE)
    subprocess.run(
        ["git", "clone", "--depth", "1", "https://github.com/MakStashkevich/terrex.git", str(SOURCE)],
        check=True,
    )
    pyproject = SOURCE / "pyproject.toml"
    content = pyproject.read_text(encoding="utf-8")
    broken = 'where = ["terrex"]'
    if broken not in content:
        raise RuntimeError("Terrex packaging layout changed; inspect pyproject.toml before building.")
    pyproject.write_text(content.replace(broken, 'where = ["."]'), encoding="utf-8")
    subprocess.run([sys.executable, "-m", "pip", "install", str(SOURCE)], check=True)
    subprocess.run(
        [sys.executable, "-c", "from terrex import Terrex, packet; print('Terrex import OK')"],
        check=True,
    )


if __name__ == "__main__":
    main()
