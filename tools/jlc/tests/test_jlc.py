"""tools.jlc 适配层 mock 测试。

在临时目录里伪造一个可执行的 ``lceda-pro`` 脚本，按环境变量
``MOCK_SCENARIO`` 回放统一 JSON 信封；不接触真实 CLI / 编辑器。

注意：假 CLI 只模拟信封与文件落盘行为，**不等于真实 lceda-pro 客户端**；
真实 CLI 缺位时的口径见 ``docs/research/cli-adapter-hardening-2026-12-09.md``。

覆盖：
- probe ok / cli-not-found / doctor ok=false（``available`` 口径）；
- open 成功但缺 sessionId；
- invoke ``ok:true`` 但磁盘缺产物（缺 netlist / 缺其余文件，必须判失败）；
- invoke ``value`` 与磁盘不符（字节数 / 焊盘数）→ 判失败；
- invoke 失败 / 超时：进程被 kill，自己开的 session 仍被关闭；
- close 失败不掩盖原始错误，只并入 stderr_tail；
- 预置输出目录失败时留 ``.failed.json`` 标记，不产出空包；
- coverage 719 / 8 口径；
- inspect-eprj3 目录结构只读解析。
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import stat
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from tools.jlc import cli  # noqa: E402

MOCK_SCRIPT = r'''#!/usr/bin/env python3
import json, os, sys, time, zipfile, io

scenario = os.environ.get("MOCK_SCENARIO", "happy")
state = os.environ.get("MOCK_STATE", "")
args = sys.argv[1:]

def emit(obj):
    sys.stdout.write(json.dumps(obj) + "\n")

def close_record(sid):
    if state:
        with open(state, "a", encoding="utf-8") as f:
            f.write(sid + "\n")

def write_pkg(d, netlist=True, truth=True, gerber=True):
    if netlist:
        with open(os.path.join(d, "netlist.net"), "w") as f:
            f.write("NET\n")
    if truth:
        truth_doc = {"lengthUnit": "mil", "padCount": 1, "pads": [
            {"num": "1", "net": "N1", "x": 0, "y": 0, "ref": "U1"}]}
        with open(os.path.join(d, "pad-truth.json"), "w") as f:
            f.write(json.dumps(truth_doc))
    if gerber:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("Gerber_TopLayer.GTL", "G1")
            zf.writestr("Drill_PTH_Through.DRL", "T1")
        with open(os.path.join(d, "gerber.zip"), "wb") as f:
            f.write(buf.getvalue())

if args[0] == "doctor":
    if scenario == "doctor-fail":
        emit({"ok": False, "error": {"message": "bridge unavailable"}})
    else:
        emit({"ok": True, "value": {"connected": True,
                                    "bridgeVersion": "4.1.70"}})
    sys.exit(0)

if args[0] == "open":
    if scenario == "open-no-sid":
        emit({"ok": True, "value": {}})
    elif scenario == "slow-open":
        time.sleep(5)
        emit({"ok": True, "value": {"sessionId": "sess-slow"}})
    else:
        emit({"ok": True, "value": {"sessionId": "sess-test-1"}})
    sys.exit(0)

if args[0] == "session":
    sid = args[args.index("--session") + 1]
    close_record(sid)
    if scenario == "close-fail":
        emit({"ok": False, "error": {"message": "close exploded"}})
        sys.exit(1)
    emit({"ok": True, "value": {"closed": True}})
    sys.exit(0)

if args[0] == "invoke":
    if scenario == "slow-invoke":
        time.sleep(5)
    ai = args.index("--args")
    a = json.loads(args[ai + 1])
    d = a["dir"]
    os.makedirs(d, exist_ok=True)
    if scenario == "missing-files":
        with open(os.path.join(d, "netlist.net"), "w") as f:
            f.write("NET\n")
        emit({"ok": True, "value": {"files": {"netlist.net": 12}}})
        sys.exit(0)
    if scenario == "missing-netlist":
        write_pkg(d, netlist=False)
        emit({"ok": True, "value": {"files": {"pad-truth.json": 1}}})
        sys.exit(0)
    if scenario in ("invoke-fail", "close-fail"):
        emit({"ok": False, "error": {"message": "boom"}})
        sys.exit(0)
    if scenario == "size-mismatch":
        write_pkg(d)
        emit({"ok": True, "value": {"files": {"netlist.net": 999,
                                              "pad-truth.json": 1}}})
        sys.exit(0)
    if scenario == "pad-count-mismatch":
        write_pkg(d)
        emit({"ok": True, "value": {"files": {"pad-truth.json": 7}}})
        sys.exit(0)
    write_pkg(d)
    emit({"ok": True, "value": {"files": {"netlist.net": 4,
                                          "pad-truth.json": 1}}})
    sys.exit(0)
'''


class JlcAdapterCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="jlc-test-")
        self.cli_dir = Path(self.tmp) / "bin"
        self.cli_dir.mkdir()
        self.cli = self.cli_dir / "lceda-pro"
        self.cli.write_text(MOCK_SCRIPT, encoding="utf-8")
        self.cli.chmod(
            self.cli.stat().st_mode
            | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH
        )
        self.state_file = Path(self.tmp) / "closed-sessions.txt"
        self._old_scenario = os.environ.get("MOCK_SCENARIO")
        self._old_state = os.environ.get("MOCK_STATE")
        os.environ["MOCK_STATE"] = str(self.state_file)
        os.environ["MOCK_SCENARIO"] = "happy"

    def tearDown(self) -> None:
        for key, val in (("MOCK_SCENARIO", self._old_scenario),
                         ("MOCK_STATE", self._old_state)):
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val

    def run_cli(self, *argv: str) -> tuple[int, dict]:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli.main(list(argv))
        lines = [ln for ln in buf.getvalue().strip().splitlines() if ln]
        self.assertTrue(lines, "应有单行 JSON 输出")
        return rc, json.loads(lines[-1])

    def closed_sessions(self) -> list[str]:
        if not self.state_file.is_file():
            return []
        return [ln.strip() for ln in self.state_file.read_text().splitlines() if ln.strip()]

    # ----------------------------- probe ----------------------------- #

    def test_probe_ok(self) -> None:
        rc, out = self.run_cli("probe", "--cli", str(self.cli))
        self.assertEqual(rc, 0)
        self.assertTrue(out["ok"])
        self.assertTrue(out["available"])
        self.assertEqual(out["version"], "4.1.70")
        self.assertTrue(out["connected"])
        self.assertEqual(out["cli"], "lceda-pro")  # 只留 basename

    def test_probe_cli_not_found(self) -> None:
        rc, out = self.run_cli("probe", "--cli", "/nonexistent/lceda-pro")
        self.assertNotEqual(rc, 0)
        self.assertFalse(out["ok"])
        self.assertFalse(out["available"])
        self.assertEqual(out["reason"], "cli-not-found")

    def test_probe_doctor_fail(self) -> None:
        os.environ["MOCK_SCENARIO"] = "doctor-fail"
        rc, out = self.run_cli("probe", "--cli", str(self.cli))
        self.assertNotEqual(rc, 0)
        self.assertFalse(out["ok"])
        self.assertFalse(out["available"])
        self.assertEqual(out["reason"], "doctor-ok-false")

    # ----------------------------- open ----------------------------- #

    def test_open_missing_session_id(self) -> None:
        os.environ["MOCK_SCENARIO"] = "open-no-sid"
        rc, out = self.run_cli("open", "--project", self.tmp,
                               "--cli", str(self.cli))
        self.assertNotEqual(rc, 0)
        self.assertFalse(out["ok"])
        self.assertEqual(out["reason"], "open-missing-session-id")

    # ----------------------------- export ---------------------------- #

    def test_export_invoke_ok_but_missing_files_fails_and_cleans(self) -> None:
        os.environ["MOCK_SCENARIO"] = "missing-files"
        out_dir = Path(self.tmp) / "pkg"
        rc, out = self.run_cli(
            "export", "--project", self.tmp, "--out", str(out_dir),
            "--cli", str(self.cli),
        )
        self.assertNotEqual(rc, 0)
        self.assertFalse(out["ok"])
        self.assertEqual(out["reason"], "missing-files")
        self.assertIn("pad-truth.json", out["missing"])
        # 自己开的 session 必须被关闭
        self.assertEqual(self.closed_sessions(), ["sess-test-1"])
        # 不产出空包：本次新建的输出目录应被清掉
        self.assertFalse(out_dir.exists())

    def test_export_ok_but_missing_netlist_fails(self) -> None:
        os.environ["MOCK_SCENARIO"] = "missing-netlist"
        out_dir = Path(self.tmp) / "pkg-net"
        rc, out = self.run_cli(
            "export", "--project", self.tmp, "--out", str(out_dir),
            "--cli", str(self.cli),
        )
        self.assertNotEqual(rc, 0)
        self.assertFalse(out["ok"])
        self.assertEqual(out["reason"], "missing-files")
        self.assertIn("netlist.net", out["missing"])
        self.assertEqual(self.closed_sessions(), ["sess-test-1"])
        self.assertFalse(out_dir.exists())

    def test_export_invoke_fail_closes_session(self) -> None:
        os.environ["MOCK_SCENARIO"] = "invoke-fail"
        out_dir = Path(self.tmp) / "pkg2"
        rc, out = self.run_cli(
            "export", "--project", self.tmp, "--out", str(out_dir),
            "--cli", str(self.cli),
        )
        self.assertNotEqual(rc, 0)
        self.assertEqual(out["reason"], "invoke-ok-false")
        self.assertEqual(self.closed_sessions(), ["sess-test-1"])

    def test_export_timeout_kills_and_closes_session(self) -> None:
        os.environ["MOCK_SCENARIO"] = "slow-invoke"
        out_dir = Path(self.tmp) / "pkg3"
        rc, out = self.run_cli(
            "export", "--project", self.tmp, "--out", str(out_dir),
            "--cli", str(self.cli), "--invoke-timeout", "1",
        )
        self.assertNotEqual(rc, 0)
        self.assertEqual(out["reason"], "invoke-timeout")
        self.assertIn("stderr_tail", out)
        # 超时 kill 后，finally 仍关闭了已打开的 session
        self.assertEqual(self.closed_sessions(), ["sess-test-1"])

    def test_export_value_size_mismatch_fails(self) -> None:
        os.environ["MOCK_SCENARIO"] = "size-mismatch"
        out_dir = Path(self.tmp) / "pkg-size"
        rc, out = self.run_cli(
            "export", "--project", self.tmp, "--out", str(out_dir),
            "--cli", str(self.cli),
        )
        self.assertNotEqual(rc, 0)
        self.assertFalse(out["ok"])
        self.assertEqual(out["reason"], "value-mismatch")
        self.assertTrue(any("netlist.net" in m for m in out["mismatches"]))
        self.assertEqual(self.closed_sessions(), ["sess-test-1"])
        self.assertFalse(out_dir.exists())

    def test_export_pad_count_mismatch_fails(self) -> None:
        os.environ["MOCK_SCENARIO"] = "pad-count-mismatch"
        out_dir = Path(self.tmp) / "pkg-pads"
        rc, out = self.run_cli(
            "export", "--project", self.tmp, "--out", str(out_dir),
            "--cli", str(self.cli),
        )
        self.assertNotEqual(rc, 0)
        self.assertFalse(out["ok"])
        self.assertEqual(out["reason"], "value-mismatch")
        self.assertTrue(any("pad-truth.json" in m for m in out["mismatches"]))
        self.assertEqual(self.closed_sessions(), ["sess-test-1"])
        self.assertFalse(out_dir.exists())

    def test_export_preexisting_dir_keeps_failed_marker(self) -> None:
        os.environ["MOCK_SCENARIO"] = "invoke-fail"
        out_dir = Path(self.tmp) / "pkg-pre"
        out_dir.mkdir()
        (out_dir / "stale.txt").write_text("stale\n", encoding="utf-8")
        rc, out = self.run_cli(
            "export", "--project", self.tmp, "--out", str(out_dir),
            "--cli", str(self.cli),
        )
        self.assertNotEqual(rc, 0)
        self.assertFalse(out["ok"])
        # 预置目录不被删；留下失败标记，不伪装成成功产物
        self.assertTrue(out_dir.is_dir())
        marker = out_dir / cli.FAILED_MARKER
        self.assertTrue(marker.is_file())
        marker_doc = json.loads(marker.read_text(encoding="utf-8"))
        self.assertFalse(marker_doc["ok"])
        self.assertEqual(marker_doc["reason"], "invoke-ok-false")
        self.assertEqual(self.closed_sessions(), ["sess-test-1"])

    def test_export_close_failure_does_not_mask_original_error(self) -> None:
        os.environ["MOCK_SCENARIO"] = "close-fail"
        out_dir = Path(self.tmp) / "pkg-close"
        rc, out = self.run_cli(
            "export", "--project", self.tmp, "--out", str(out_dir),
            "--cli", str(self.cli),
        )
        self.assertNotEqual(rc, 0)
        # 原始错误仍是 invoke 失败，不被 close 失败顶替
        self.assertEqual(out["reason"], "invoke-ok-false")
        self.assertFalse(out["session_close"]["closed"])
        self.assertIn("[session-close]", out["stderr_tail"])
        # close 仍被尝试调用一次
        self.assertEqual(self.closed_sessions(), ["sess-test-1"])

    def test_export_happy_path(self) -> None:
        out_dir = Path(self.tmp) / "pkg4"
        rc, out = self.run_cli(
            "export", "--project", self.tmp, "--out", str(out_dir),
            "--cli", str(self.cli),
        )
        self.assertEqual(rc, 0, out)
        self.assertTrue(out["ok"])
        for rel in ("netlist.net", "pad-truth.json",
                    "gerber/Gerber_TopLayer.GTL",
                    "gerber/Drill_PTH_Through.DRL"):
            self.assertIn(rel, out["files"])
            self.assertTrue((out_dir / rel).is_file())
        self.assertTrue(out["session_close"]["closed"])

    # ----------------------------- close ---------------------------- #

    def test_close_idempotent(self) -> None:
        rc, out = self.run_cli("close", "--session", "sess-x",
                               "--cli", str(self.cli))
        self.assertEqual(rc, 0)
        self.assertTrue(out["ok"])
        self.assertTrue(out["closed"])
        self.assertEqual(self.closed_sessions(), ["sess-x"])

    # --------------------------- coverage ---------------------------- #

    def test_coverage_719_over_8(self) -> None:
        truth = {"lengthUnit": "mil", "padCount": 719,
                 "pads": [{"num": str(i), "net": "N", "x": 0, "y": 0,
                           "ref": "U1"} for i in range(8)]}
        truth_path = Path(self.tmp) / "pad-truth.json"
        truth_path.write_text(json.dumps(truth), encoding="utf-8")
        rc, out = self.run_cli("coverage", "--pad-truth", str(truth_path))
        self.assertEqual(rc, 0)
        self.assertEqual(out["declared"], 719)
        self.assertEqual(out["actual"], 8)
        self.assertAlmostEqual(out["ratio"], 8 / 719, places=6)

    # ------------------------- inspect-eprj3 ------------------------- #

    def _build_fixture_tree(self) -> Path:
        proj = Path(self.tmp) / "Board.eprj3-proj"
        sch = proj / "sch" / "Schematic1"
        pcb = proj / "pcb"
        panel = proj / "panel"
        for d in (sch, pcb, panel):
            d.mkdir(parents=True)
        index = {
            "name": "Board",
            "profile": {
                "schematics": {"6517": {"uuid": "6517", "name": "Schematic1"}},
                "pcbs": {"3381": {"uuid": "3381", "title": "PCB1"}},
                "panels": {},
            },
        }
        (proj / "Board.eprj3").write_text(json.dumps(index), encoding="utf-8")
        (sch / "P1.esch2").write_text('{"type": "sheet"}\n', encoding="utf-8")
        (sch / "Schematic1.ecfg").write_text("{}\n", encoding="utf-8")
        (sch / "Schematic1.evar").write_text("{}\n", encoding="utf-8")
        (pcb / "PCB1.epcb2").write_text('{"type": "pcb"}\n', encoding="utf-8")
        (panel / "Panel1.epan2").write_text('{"type": "panel"}\n', encoding="utf-8")
        return proj

    def test_inspect_eprj3_tree(self) -> None:
        proj = self._build_fixture_tree()
        rc, out = self.run_cli("inspect-eprj3", "--project", str(proj))
        self.assertEqual(rc, 0, out)
        self.assertTrue(out["ok"])
        self.assertEqual(out["index"], "Board.eprj3")
        self.assertEqual(out["counts"],
                         {"schematics": 1, "sheets": 1, "pcbs": 1, "panels": 1})
        self.assertEqual(out["schematics"][0]["pages"], ["P1.esch2"])
        self.assertEqual(out["pcbs"], ["PCB1.epcb2"])
        self.assertEqual(out["panels"], ["Panel1.epan2"])
        self.assertEqual(out["warnings"], [])

    def test_inspect_eprj3_via_index_file(self) -> None:
        proj = self._build_fixture_tree()
        rc, out = self.run_cli("inspect-eprj3",
                               "--project", str(proj / "Board.eprj3"))
        self.assertEqual(rc, 0, out)
        self.assertEqual(out["counts"]["pcbs"], 1)


if __name__ == "__main__":
    unittest.main()
