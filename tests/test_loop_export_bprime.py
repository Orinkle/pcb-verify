"""B2-06 方案 B′ 投影器（opt-in）自测。

覆盖口径：
- 默认路径不产出 v2 字段；显式 ``emit_v2=True`` 才投影；
- ``severity_l0`` 只落四档枚举 blocker/major/minor/info；
- v2 记录不含 ``severity`` 键；``pre_existing`` 进 ``flags`` 而非顶层布尔；
- 单条入口 ``project_finding`` 与批量入口 ``project_findings`` 各自有默认/开关用例，
  且两者对同一 finding 的投影结果一致；
- 本模块从仓库 ``kernel/`` 加载（不读 /mnt/d/Temp/v1 外部副本）；
- 仓库内除本测试外，任何模块都不得 import ``kernel.loop_export``。
"""

import re
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import kernel.loop_export as loop_export  # noqa: E402


def _v1_findings() -> list:
    return [
        {"finding_id": "F000001", "fingerprint": "aaaaaaaaaaaaaaaa", "code": "OPEN_CIRCUIT",
         "detector": "kernel.equivalence", "layer": "TopLayer",
         "evidence": {"source_files": ["x.gtl"]}, "severity": "blocker"},
        {"finding_id": "F000002", "fingerprint": "bbbbbbbbbbbbbbbb", "code": "DANGLING_TRACK",
         "detector": "kernel.gerber", "layer": "TopLayer",
         "evidence": {"source_files": ["y.gtl"]}, "severity": "important"},
        {"finding_id": "F000003", "fingerprint": "cccccccccccccccc", "code": "NON_ORTHOGONAL_TRACK",
         "detector": "kernel.gerber", "layer": "TopLayer",
         "evidence": {"source_files": ["z.gtl"]}, "severity": "nit"},
        {"finding_id": "F000004", "fingerprint": "dddddddddddddddd", "code": "SHORT_CIRCUIT",
         "detector": "kernel.equivalence", "layer": "multi",
         "evidence": {"source_files": ["w.gtl"]}, "severity": "pre_existing",
         "pre_existing": True},
    ]


class TestModuleOrigin(unittest.TestCase):
    def test_loaded_from_repo_kernel_not_external_copy(self) -> None:
        module_file = Path(loop_export.__file__).resolve()
        repo_kernel = (REPO_ROOT / "kernel").resolve()
        self.assertTrue(
            module_file.is_relative_to(repo_kernel),
            f"模块文件不在仓库 kernel/ 下: {module_file}",
        )
        self.assertNotIn(
            "/mnt/d/Temp",
            str(module_file),
            f"误从外部副本加载: {module_file}",
        )
        self.assertTrue(module_file.exists())


class TestOptInDefault(unittest.TestCase):
    def test_default_emits_no_v2_fields(self) -> None:
        findings = _v1_findings()
        projected = loop_export.project_findings(findings)
        self.assertEqual(len(projected), len(findings))
        for original, record in zip(findings, projected):
            self.assertEqual(record, dict(original))
            self.assertNotIn("severity_l0", record)
            self.assertNotIn("id", record)
            # v1 键在默认路径保留
            self.assertIn("finding_id", record)
            self.assertIn("severity", record)

    def test_default_does_not_mutate_input(self) -> None:
        findings = _v1_findings()
        loop_export.project_findings(findings)
        for record in findings:
            self.assertIn("finding_id", record)
            self.assertNotIn("severity_l0", record)


class TestV2Projection(unittest.TestCase):
    def test_enum_is_closed_four_levels(self) -> None:
        self.assertEqual(
            set(loop_export.V2_SEVERITY_LEVELS),
            {"blocker", "major", "minor", "info"},
        )
        self.assertEqual(len(loop_export.V2_SEVERITY_LEVELS), 4)

    def test_severity_l0_maps_into_four_level_enum(self) -> None:
        projected = loop_export.project_findings(_v1_findings(), emit_v2=True)
        expected = {
            "F000001": "blocker",
            "F000002": "major",
            "F000003": "minor",
            "F000004": "info",
        }
        self.assertEqual(len(projected), 4)
        for record in projected:
            self.assertIn(record["severity_l0"], loop_export.V2_SEVERITY_LEVELS)
            self.assertEqual(record["severity_l0"], expected[record["id"]])

    def test_no_severity_key_on_v2_record(self) -> None:
        projected = loop_export.project_findings(_v1_findings(), emit_v2=True)
        for record in projected:
            self.assertNotIn("severity", record)
            self.assertNotIn("finding_id", record)

    def test_pre_existing_lives_in_flags_not_top_level(self) -> None:
        projected = loop_export.project_findings(_v1_findings(), emit_v2=True)
        pre = next(r for r in projected if r["id"] == "F000004")
        self.assertIn("pre_existing", pre["flags"])
        self.assertNotIn("pre_existing", pre)
        for record in projected:
            if record["id"] != "F000004":
                self.assertEqual(record["flags"], [])

    def test_unknown_severity_falls_back_to_info(self) -> None:
        findings = [{"finding_id": "F000005", "code": "X", "evidence": {}, "severity": "weird"}]
        projected = loop_export.project_findings(findings, emit_v2=True)
        self.assertEqual(projected[0]["severity_l0"], "info")
        self.assertIn("info", loop_export.V2_SEVERITY_LEVELS)


class TestSingleEntry(unittest.TestCase):
    """单条公开入口 ``project_finding`` 的独立守卫（不依赖批量入口间接覆盖）。"""

    def test_single_default_no_v2_fields_and_copies_input(self) -> None:
        finding = _v1_findings()[0]
        out = loop_export.project_finding(finding)
        self.assertEqual(out, dict(finding))
        self.assertNotIn("severity_l0", out)
        self.assertNotIn("id", out)
        self.assertIn("finding_id", out)
        self.assertIn("severity", out)

    def test_single_default_does_not_mutate_input(self) -> None:
        finding = dict(_v1_findings()[0])
        loop_export.project_finding(finding)
        self.assertIn("finding_id", finding)
        self.assertNotIn("severity_l0", finding)

    def test_single_emit_v2_contract(self) -> None:
        plain = next(f for f in _v1_findings() if f["finding_id"] == "F000001")
        out_plain = loop_export.project_finding(plain, emit_v2=True)
        self.assertIn(out_plain["severity_l0"], loop_export.V2_SEVERITY_LEVELS)
        self.assertEqual(out_plain["severity_l0"], "blocker")
        self.assertNotIn("severity", out_plain)
        self.assertNotIn("finding_id", out_plain)
        self.assertEqual(out_plain["flags"], [])

        pre = next(f for f in _v1_findings() if f["finding_id"] == "F000004")
        out_pre = loop_export.project_finding(pre, emit_v2=True)
        self.assertEqual(out_pre["severity_l0"], "info")
        self.assertIn("pre_existing", out_pre["flags"])
        self.assertNotIn("pre_existing", out_pre)
        self.assertNotIn("severity", out_pre)

    def test_single_matches_batch_for_both_modes(self) -> None:
        for finding in _v1_findings():
            for emit in (False, True):
                single = loop_export.project_finding(finding, emit_v2=emit)
                batch = loop_export.project_findings([finding], emit_v2=emit)[0]
                self.assertEqual(single, batch)


_IMPORT_RE = re.compile(
    r"(from\s+kernel\.loop_export\b|import\s+kernel\.loop_export\b"
    r"|from\s+\.loop_export\b|import\s+loop_export\b|kernel\.loop_export\b)"
)


class TestNoInternalImport(unittest.TestCase):
    def test_no_other_module_imports_loop_export(self) -> None:
        skip_dirs = {"runs", "fixtures", "out", "data", "__pycache__", ".git", ".venv", "docs"}
        offenders = []
        for path in REPO_ROOT.rglob("*.py"):
            rel_parts = set(path.relative_to(REPO_ROOT).parts)
            if rel_parts & skip_dirs:
                continue
            if path.resolve() == Path(__file__).resolve():
                continue
            text = path.read_text(encoding="utf-8")
            for lineno, line in enumerate(text.splitlines(), start=1):
                if _IMPORT_RE.search(line):
                    offenders.append(f"{path.relative_to(REPO_ROOT)}:{lineno}: {line.strip()}")
        self.assertEqual(offenders, [], f"发现仓内其他模块引用 loop_export:\n" + "\n".join(offenders))


if __name__ == "__main__":
    unittest.main()
