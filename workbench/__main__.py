"""Rocky Workbench 命令。在项目目录执行 python3 -m workbench。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from workbench.cli import main

if __name__ == "__main__":
    sys.exit(main())
