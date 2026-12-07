"""T3 盲测框架自测：sanitize 去标识 / 幂等 / 盲键 schema，score 命中与误报判定，
以及对基线夹具与 M1 变异体的端到端盲跑评分。

只跑本模块::

    python3 -m unittest tests.test_blind -v
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from eval.blind import sanitize, score  # noqa: E402

FIXTURE_BLINK = REPO_ROOT / "fixtures" / "blink" / "out"
FIXTURE_PAD_TRUTH = REPO_ROOT / "fixtures" / "blink" / "pad-truth.json"
FIXTURE_M1 = REPO_ROOT / "fixtures" / "mutants" / "M1_open_circuit"

CREATED_AT = "2026-12-07T15:00:00+08:00"

_TOP_GERBER = """%FSLAX45Y45*%
%MOMM*%
%TF.FileFunction,Copper,L1,Top*%
%TF.FilePolarity,Dark*%
G04 Layer: TopLayer*
G04 EasyEDA Pro v4.1.123, 2026-12-04 15:10:30*
%ADD10C,0.5*%
%TO.J1.1*%
G01X10000Y10000D03*
M02*
"""

_BOTTOM_GERBER = """%FSLAX45Y45*%
%MOMM*%
%TF.FileFunction,Copper,L1,Bottom*%
%ADD10C,0.5*%
%TO.J1.2*%
G01X10000Y20000D03*
M02*
"""

_DRILL = """;TYPE=PLATED
;EasyEDA Pro Client v4.1.123, 2026-12-04 15:10:30
M48
METRIC,LZ,0000.00000
T01C0.30480
%
G05
G90
T01
X38100Y20320
M30
"""

_NETLIST = """PROTEL NETLIST 2.0
(
CTRL
J1-1
)
"""

_PAD_TRUTH = json.dumps({
    "lengthUnit": "mil",
    "pads": [{"num": "1", "net": "CTRL", "layer": 1,
              "x": 50, "y": 150, "ref": "J1"}],
})

_UCAMCO_COPPER = """%FSLAX45Y45*%
%MOMM*%
%TF.GenerationSoftware,KiCad,Pcbnew,8.99*%
%TF.CreationDate,2024-03-11T18:45:51+01:00*%
%TF.ProjectId,kit-dev-coldfire-xilinx_5213,6b69,2*%
%TF.FileFunction,Copper,L4,Bot*%
%TF.FilePolarity,Positive*%
%ADD10C,0.5*%
G01X10000Y10000D03*
M02*
"""

_UCAMCO_PASTE = """%FSLAX45Y45*%
%MOMM*%
%TF.FileFunction,Paste,Bot*%
%TF.FilePolarity,Positive*%
%ADD10C,0.5*%
M02*
"""

_GENERIC_GERBER = """%FSLAX45Y45*%
%MOMM*%
%ADD10C,0.5*%
G01X10000Y10000D03*
M02*
"""


def _make_source(tmp: Path) -> Path:
    src = tmp / "src"
    gerber = src / "gerber"
    gerber.mkdir(parents=True)
    (gerber / "Gerber_TopLayer.GTL").write_text(_TOP_GERBER, encoding="utf-8", newline="\n")
    (gerber / "Gerber_BottomLayer.GBL").write_text(_BOTTOM_GERBER, encoding="utf-8", newline="\n")
    (gerber / "Drill_PTH_Through.DRL").write_text(_DRILL, encoding="utf-8", newline="\n")
    (src / "netlist.net").write_text(_NETLIST, encoding="utf-8", newline="\n")
    (src / "pad-truth.json").write_text(_PAD_TRUTH, encoding="utf-8", newline="\n")
    (src / "README.md").write_text("# 工程说明\n", encoding="utf-8", newline="\n")
    (gerber / "PCB下单必读.txt").write_text("下单说明\n", encoding="utf-8", newline="\n")
    return src


def _run_cli(package: Path, out: Path, pad_truth: Optional[Path]) -> subprocess.CompletedProcess:
    cmd = [sys.executable, "-m", "kernel.cli",
           "--package", str(package),
           "--truth", str(package / "netlist.net"),
           "--out", str(out)]
    if pad_truth:
        cmd += ["--pad-truth", str(pad_truth)]
    return subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True)


class TestSanitize(unittest.TestCase):
    def test_strips_identifiers_and_keeps_tf(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            src = _make_source(tmp)
            out = tmp / "blind"
            key = sanitize.build_blind(
                src, out, seed="t1", clean=True, source_label="synthetic",
                created_at=CREATED_AT,
            )
            pkg = out / "package"
            names = {p.name for p in pkg.iterdir()}

            # 文档 / 飞针表 / pad-truth 不进盲包；netlist 保留。
            self.assertNotIn("README.md", names)
            self.assertNotIn("PCB下单必读.txt", names)
            self.assertNotIn("pad-truth.json", names)
            self.assertIn("netlist.net", names)
            self.assertTrue(any(n.startswith("Gerber_L") for n in names))
            self.assertTrue(any(n.startswith("Drill_D") for n in names))

            top = next(p for p in pkg.glob("Gerber_L*.gbr")
                       if "Top" in (p.read_text(encoding="utf-8")))
            text = top.read_text(encoding="utf-8")
            self.assertNotIn("G04", text)
            self.assertNotIn("%TO", text)
            self.assertIn("%TF.FileFunction,Copper,L1,Top*%", text)
            self.assertIn("%TF.FilePolarity,Dark*%", text)

            manifest = json.loads((pkg / "manifest.json").read_text(encoding="utf-8"))
            manifest_text = json.dumps(manifest, ensure_ascii=False)
            # manifest 不含源文件名 / 源工程名。
            self.assertNotIn("TopLayer", manifest_text)
            self.assertNotIn(".GTL", manifest_text)
            roles = {f["name"]: f["role"] for f in manifest["files"]}
            self.assertEqual(roles["L01.gbr"], "copper")

            sanitize.validate_key(key)
            self.assertTrue(key["expected"]["clean"])
            self.assertEqual(key["expected"]["codes"], [])
            self.assertIn("pad-truth.json", key["withheld"])

    def test_role_reads_header_ucamco_style(self) -> None:
        # 文件名无语义，层身份只由头属性决定；铜层 role=copper 并保留原文
        # FileFunction；非铜图形层 role=gerber，层义留在 file_function。
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            src = tmp / "src"
            src.mkdir()
            (src / "board-l4.gbr").write_text(_UCAMCO_COPPER, encoding="utf-8", newline="\n")
            (src / "board-paste.gbr").write_text(_UCAMCO_PASTE, encoding="utf-8", newline="\n")
            out = tmp / "blind"
            sanitize.build_blind(src, out, seed="u1", clean=True,
                                 created_at=CREATED_AT)
            manifest = json.loads((out / "package" / "manifest.json")
                                  .read_text(encoding="utf-8"))
            gerbers = {f["file_function"]: f for f in manifest["files"]
                       if f["kind"] == "gerber"}
            copper = gerbers["Copper,L4,Bot"]
            self.assertEqual(copper["role"], "copper")
            self.assertEqual(copper["side"], "bottom")
            paste = gerbers["Paste,Bot"]
            self.assertEqual(paste["role"], "gerber")
            self.assertEqual(paste["side"], "bottom")

            copper_text = (out / "package" / copper["disk_name"]).read_text(
                encoding="utf-8")
            self.assertIn("%TF.FileFunction,Copper,L4,Bot*%", copper_text)
            # 泄漏性 TF（软件 / 日期 / 工程 ID）已剥，工程名不进 manifest。
            self.assertNotIn("GenerationSoftware", copper_text)
            self.assertNotIn("CreationDate", copper_text)
            self.assertNotIn("ProjectId", copper_text)
            self.assertNotIn("coldfire", json.dumps(manifest, ensure_ascii=False))

    def test_fallback_role_when_header_missing(self) -> None:
        # 头属性缺失且文件名无语义：兜底 role=gerber，注入中性 FileFunction。
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            src = tmp / "src"
            src.mkdir()
            (src / "layer-x.gbr").write_text(_GENERIC_GERBER, encoding="utf-8", newline="\n")
            out = tmp / "blind"
            sanitize.build_blind(src, out, seed="f1", clean=True,
                                 created_at=CREATED_AT)
            manifest = json.loads((out / "package" / "manifest.json")
                                  .read_text(encoding="utf-8"))
            entry = [f for f in manifest["files"] if f["kind"] == "gerber"][0]
            self.assertEqual(entry["role"], "gerber")
            text = (out / "package" / entry["disk_name"]).read_text(encoding="utf-8")
            self.assertIn("%TF.FileFunction,Gerber,Unspecified*%", text)

    def test_empty_source_refuses_and_writes_nothing(self) -> None:
        # 空源目录（或只有文档 / netlist，无可识别层文件）：直接报错，
        # 不落 package / key；CLI 同样非 0 退出。
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            src = tmp / "empty"
            src.mkdir()
            (src / "README.md").write_text("# 说明\n", encoding="utf-8")
            (src / "netlist.net").write_text(_NETLIST, encoding="utf-8")
            out = tmp / "blind"

            with self.assertRaises(sanitize.SanitizeError):
                sanitize.build_blind(src, out, seed="e1", clean=True)
            self.assertFalse(out.exists())

            rc = sanitize.main(["--source", str(src), "--out", str(out),
                                "--seed", "e1", "--clean"])
            self.assertEqual(rc, 2)
            self.assertFalse(out.exists())

    def test_missing_referenced_files_refuse(self) -> None:
        # --pad-truth / --expect 指向缺失文件或目录时同样报错，不写产物。
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            src = _make_source(tmp)
            out = tmp / "blind"

            with self.assertRaises(sanitize.SanitizeError):
                sanitize.build_blind(src, out, seed="m1", clean=True,
                                     pad_truth_src=tmp / "missing.json")
            self.assertFalse(out.exists())

            with self.assertRaises(sanitize.SanitizeError):
                sanitize.build_blind(src, out, seed="m2", clean=True,
                                     expect_dir=tmp / "missing-run")
            self.assertFalse(out.exists())

    def test_idempotent_same_seed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            src = _make_source(tmp)
            out1, out2 = tmp / "b1", tmp / "b2"
            sanitize.build_blind(src, out1, seed="7", clean=True,
                                 created_at=CREATED_AT)
            sanitize.build_blind(src, out2, seed="7", clean=True,
                                 created_at=CREATED_AT)
            key1 = json.loads((out1 / "key.json").read_text(encoding="utf-8"))
            key2 = json.loads((out2 / "key.json").read_text(encoding="utf-8"))
            self.assertEqual(key1["case_id"], key2["case_id"])
            self.assertEqual(
                sorted(p.name for p in (out1 / "package").iterdir()),
                sorted(p.name for p in (out2 / "package").iterdir()),
            )
            for p1 in sorted((out1 / "package").rglob("*")):
                if p1.is_file():
                    p2 = out2 / "package" / p1.relative_to(out1 / "package")
                    self.assertEqual(p1.read_bytes(), p2.read_bytes())
            self.assertEqual(
                (out1 / "key.json").read_bytes(),
                (out2 / "key.json").read_bytes(),
            )

    def test_key_schema_rejects_bad(self) -> None:
        good = {
            "schema_version": "1.0.0", "case_id": "case-abc123",
            "source": "x", "license": "internal",
            "expected": {"verdict": "equivalent", "clean": True, "codes": []},
            "withheld": [], "notes": "", "created_at": CREATED_AT,
        }
        sanitize.validate_key(good)  # 不抛
        bad_clean = dict(good, expected=dict(good["expected"], clean="yes"))
        with self.assertRaises(ValueError):
            sanitize.validate_key(bad_clean)
        bad_coord = dict(good, expected={
            "verdict": None, "clean": False,
            "codes": [{"code": "OPEN_CIRCUIT", "at_mm": [1.0]}],
        })
        with self.assertRaises(ValueError):
            sanitize.validate_key(bad_coord)


def _write_run(tmp: Path, findings: List[Dict[str, Any]], verdict: str,
               exit_code: int = 0, duration_ms: float = 3.0) -> Path:
    run = tmp / "run"
    run.mkdir(parents=True, exist_ok=True)
    (run / "findings.json").write_text(
        json.dumps(findings, ensure_ascii=False), encoding="utf-8", newline="\n")
    (run / "verdict.json").write_text(
        json.dumps({"verdict": verdict, "exit_code": exit_code}),
        encoding="utf-8", newline="\n")
    (run / "run-manifest.json").write_text(
        json.dumps({"exit_code": exit_code, "duration_ms": duration_ms}),
        encoding="utf-8", newline="\n")
    return run


def _finding(code: str, x: float, y: float, severity: str = "blocker") -> Dict[str, Any]:
    return {
        "schema_version": "1.0.0", "finding_id": "F000001",
        "fingerprint": "0123456789abcdef", "code": code,
        "detector": "kernel.equivalence", "layer": "multi",
        "evidence": {"source_files": ["L01.gbr"],
                     "coordinates_mm": [{"x": x, "y": y, "role": "pad"}]},
        "severity": severity,
    }


def _key(expected: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "schema_version": "1.0.0", "case_id": "case-test01",
        "source": "x", "license": "internal", "expected": expected,
        "withheld": [], "notes": "", "created_at": CREATED_AT,
    }


class TestScore(unittest.TestCase):
    def test_pass_hit_and_position(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            run = _write_run(tmp, [_finding("OPEN_CIRCUIT", 1.27, 3.81)],
                             "not_equivalent")
            k = _key({"verdict": "not_equivalent", "clean": False, "codes": [
                {"code": "OPEN_CIRCUIT", "at_mm": [1.27, 3.81], "tol_mm": 0.1}]})
            summary = score.score(run, k)
            self.assertTrue(summary["passed"])
            self.assertEqual(summary["codes_hit"], 1)
            self.assertEqual(summary["pos_ok"], 1)
            self.assertEqual(summary["fp"], 0)
            self.assertEqual(score.main(["--findings", str(run), "--key", _write_key(tmp, k)]), 0)

    def test_missing_code_exit_1(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            run = _write_run(tmp, [_finding("SHORT_CIRCUIT", 1.0, 1.0)],
                             "not_equivalent")
            k = _key({"verdict": "not_equivalent", "clean": False, "codes": [
                {"code": "OPEN_CIRCUIT", "at_mm": None, "tol_mm": 0.1}]})
            summary = score.score(run, k)
            self.assertFalse(summary["passed"])
            self.assertEqual(summary["missing_codes"], ["OPEN_CIRCUIT"])
            self.assertEqual(score.main(["--findings", str(run), "--key", _write_key(tmp, k)]), 1)

    def test_position_miss_exit_1(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            run = _write_run(tmp, [_finding("OPEN_CIRCUIT", 9.0, 9.0)],
                             "not_equivalent")
            k = _key({"verdict": "not_equivalent", "clean": False, "codes": [
                {"code": "OPEN_CIRCUIT", "at_mm": [1.27, 3.81], "tol_mm": 0.1}]})
            summary = score.score(run, k)
            self.assertFalse(summary["passed"])
            self.assertEqual(len(summary["position_misses"]), 1)

    def test_clean_board_false_positive_exit_1(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            run = _write_run(
                tmp,
                [_finding("MISSING_PAD", 1.0, 1.0),
                 _finding("DANGLING_TRACK", 2.0, 2.0, severity="nit")],
                "equivalent")
            k = _key({"verdict": "equivalent", "clean": True, "codes": []})
            summary = score.score(run, k)
            self.assertFalse(summary["passed"])
            self.assertEqual(summary["fp"], 1)
            self.assertEqual(summary["nit"], 1)

    def test_verdict_mismatch_exit_1(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            run = _write_run(tmp, [], "not_equivalent")
            k = _key({"verdict": "equivalent", "clean": True, "codes": []})
            summary = score.score(run, k)
            self.assertFalse(summary["passed"])
            self.assertFalse(summary["verdict_ok"])


def _write_key(tmp: Path, k: Dict[str, Any]) -> str:
    p = tmp / "key.json"
    p.write_text(json.dumps(k, ensure_ascii=False, indent=2) + "\n",
                 encoding="utf-8", newline="\n")
    return str(p)


class TestEndToEnd(unittest.TestCase):
    def test_blink_clean_board_blind_run(self) -> None:
        if not FIXTURE_BLINK.exists():
            self.skipTest("blink 夹具缺失")
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            out = tmp / "blind"
            key = sanitize.build_blind(
                FIXTURE_BLINK, out, seed="e2e-clean", clean=True,
                source_label="blink", keep_pad_truth=True,
                pad_truth_src=FIXTURE_PAD_TRUTH, created_at=CREATED_AT,
            )
            pkg = out / "package"
            manifest = json.loads((pkg / "manifest.json").read_text(encoding="utf-8"))
            copper = [f for f in manifest["files"] if f["role"] == "copper"]
            self.assertTrue(copper, "盲包必须含铜层")
            # 重命名后层身份仍由 FileFunction 表达；kernel 可解析。
            run = tmp / "run"
            proc = _run_cli(pkg, run, pkg / "pad-truth.json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            verdict = json.loads((run / "verdict.json").read_text(encoding="utf-8"))
            self.assertEqual(verdict["verdict"], "equivalent")
            summary = score.score(run, key)
            self.assertTrue(summary["passed"], summary)

    def test_m1_open_circuit_blind_run(self) -> None:
        if not FIXTURE_M1.exists():
            self.skipTest("M1 夹具缺失")
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            out = tmp / "blind"
            key = sanitize.build_blind(
                FIXTURE_M1, out, seed="e2e-m1", source_label="M1_open_circuit",
                verdict="not_equivalent",
                extra_codes=[{"code": "OPEN_CIRCUIT", "at_mm": [1.27, 3.81],
                              "tol_mm": 0.1}],
                keep_pad_truth=True, pad_truth_src=FIXTURE_PAD_TRUTH,
                created_at=CREATED_AT,
            )
            pkg = out / "package"
            run = tmp / "run"
            proc = _run_cli(pkg, run, pkg / "pad-truth.json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            summary = score.score(run, key)
            self.assertTrue(summary["passed"], summary)
            self.assertEqual(summary["codes_hit"], 1)
            self.assertEqual(summary["pos_ok"], 1)


if __name__ == "__main__":
    unittest.main()
