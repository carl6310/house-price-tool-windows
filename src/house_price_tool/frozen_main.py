from __future__ import annotations

import os
import sys
from pathlib import Path


def _runtime_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def main() -> None:
    runtime_dir = _runtime_dir()
    output_dir = runtime_dir / "outputs"
    output_dir.mkdir(exist_ok=True)
    os.environ.setdefault("HOUSE_PRICE_TOOL_OUTPUT_DIR", str(output_dir))

    from house_price_tool.web_main import main as web_main

    web_main()


if __name__ == "__main__":
    main()
