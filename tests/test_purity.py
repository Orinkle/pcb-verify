"""纯度自检：kernel/ 不允许 openai / anthropic / requests / yaml / numpy 等依赖。"""

import re
import unittest
from pathlib import Path
from typing import List

REPO_ROOT = Path(__file__).resolve().parent.parent
KERNEL_DIR = REPO_ROOT / "kernel"

FORBIDDEN = ("openai", "anthropic", "requests", "yaml", "numpy")

_IMPORT_RE = re.compile(r"^\s*(?:from|import)\s+([\w.]+)")


class TestKernelPurity(unittest.TestCase):
    def test_no_forbidden_imports(self) -> None:
        offenders: List[str] = []
        for py in KERNEL_DIR.glob("*.py"):
            for line in py.read_text(encoding="utf-8").splitlines():
                m = _IMPORT_RE.match(line)
                if not m:
                    continue
                module = m.group(1)
                for bad in FORBIDDEN:
                    if module == bad or module.startswith(bad + "."):
                        offenders.append(f"{py.name}: {line.strip()}")
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
