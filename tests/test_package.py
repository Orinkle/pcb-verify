"""W4 package 自测：单位换算三套、Protel2 网表、pad-truth、文件发现。"""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from kernel import package
from kernel.model import KernelError

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURE = REPO_ROOT / "fixtures" / "blink" / "out"
PAD_TRUTH = REPO_ROOT / "fixtures" / "blink" / "pad-truth.json"


class TestToMm(unittest.TestCase):
    def test_mm(self) -> None:
        self.assertAlmostEqual(package.to_mm(12.7, "mm"), 12.7, places=6)

    def test_mil(self) -> None:
        # 50 mil = 1.27 mm；210.34 mil ≈ 5.342636 mm（0.001 mm 级误差内）。
        self.assertAlmostEqual(package.to_mm(50, "mil"), 1.27, places=6)
        self.assertAlmostEqual(package.to_mm(210.34, "mil"), 5.342636, places=3)

    def test_inch(self) -> None:
        self.assertAlmostEqual(package.to_mm(1, "inch"), 25.4, places=6)

    def test_hundredth_inch(self) -> None:
        # 0.01 inch 单位：100 个 0.01 inch = 1 inch = 25.4 mm。
        self.assertAlmostEqual(package.to_mm(100, "0.01inch"), 25.4, places=6)
        self.assertAlmostEqual(package.to_mm(100, "0.01 in"), 25.4, places=6)

    def test_unknown_unit_raises(self) -> None:
        with self.assertRaises(KernelError):
            package.to_mm(1, "fathom")


class TestTruthParse(unittest.TestCase):
    def test_netlist_baseline(self) -> None:
        nets, pin_net = package.load_netlist(str(FIXTURE / "netlist.net"))
        self.assertEqual(len(nets), 3)
        self.assertEqual(len(pin_net), 6)
        self.assertEqual(nets["CTRL"], ["J1.1", "R1.1"])
        self.assertEqual(pin_net["D1.2"], "GND")

    def test_pad_truth_coords_mm(self) -> None:
        pads = package.load_pad_truth(str(PAD_TRUTH))
        net, x, y = pads["J1.1"]
        self.assertEqual(net, "CTRL")
        self.assertAlmostEqual(x, 1.27, places=3)
        self.assertAlmostEqual(y, 3.81, places=3)

    def test_discover_groups(self) -> None:
        groups = package.discover(str(FIXTURE))
        self.assertGreaterEqual(len(groups["gerber"]), 8)
        self.assertEqual(len(groups["drill"]), 2)
        self.assertEqual(len(groups["netlist"]), 1)


class TestNpthMetadata(unittest.TestCase):
    def test_npth_count_recorded_in_metadata(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "Drill_PTH.DRL").write_text(
                "M48\nMETRIC\nT01C0.3\n%\nT01\nX1.0Y2.0\nM30\n",
                encoding="utf-8")
            (d / "Drill_NPTH.DRL").write_text(
                ";TYPE=NON_PLATED\nM48\nMETRIC\nT01C0.7\n%\nT01\n"
                "X3.0Y4.0\nX5.0Y6.0\nM30\n", encoding="utf-8")
            pkg = package.load_package(str(d))
            self.assertEqual(pkg.metadata["npth_drills"], "2")
            self.assertIn("Drill_NPTH.DRL", pkg.metadata["npth_files"])
            plated = [v for v in pkg.drills if v.plated]
            npth = [v for v in pkg.drills if not v.plated]
            self.assertEqual(len(plated), 1)
            self.assertEqual(len(npth), 2)


class TestManifestDiscovery(unittest.TestCase):
    def _neutral_package(self, tmp: str, missing: bool = False) -> Path:
        d = Path(tmp)
        gerber_src = FIXTURE / "gerber" / "Gerber_TopLayer.GTL"
        body = gerber_src.read_text(encoding="utf-8")
        # 中性名回退不到文件名；层身份以 %TF.FileFunction 头属性为准。
        body = body.replace(
            "%MOMM*%", "%MOMM*%\n%TF.FileFunction,Copper,L1,Top*%")
        (d / "L01.gbr").write_text(body, encoding="utf-8")
        shutil.copyfile(FIXTURE / "gerber" / "Drill_PTH_Through.DRL", d / "D01.drl")
        shutil.copyfile(FIXTURE / "netlist.net", d / "netlist.net")
        shutil.copyfile(PAD_TRUTH, d / "pad-truth.json")
        files = [
            {"name": "L01.gbr", "role": "copper",
             "file_function": "Copper,L1,Top"},
            {"name": "D01.drl", "role": "drill"},
            {"name": "netlist.net", "role": "netlist"},
            {"name": "pad-truth.json", "role": "pad_truth"},
        ]
        if missing:
            files.append({"name": "Nope.gbr", "role": "copper"})
        (d / "manifest.json").write_text(
            json.dumps({"files": files}), encoding="utf-8")
        return d

    def test_discover_routes_by_role_neutral_names(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = self._neutral_package(tmp)
            groups = package.discover(str(d))
            self.assertEqual([Path(p).name for p in groups["gerber"]], ["L01.gbr"])
            self.assertEqual([Path(p).name for p in groups["drill"]], ["D01.drl"])
            self.assertEqual(
                [Path(p).name for p in groups["netlist"]], ["netlist.net"])
            self.assertEqual(
                [Path(p).name for p in groups["pad_truth"]], ["pad-truth.json"])

    def test_load_package_neutral_names_parses_pads(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = self._neutral_package(tmp)
            pkg = package.load_package(str(d))
            self.assertGreaterEqual(len(pkg.layers), 1)
            pads = sum(len(layer.pads) for layer in pkg.layers.values())
            self.assertGreater(pads, 0)

    def test_manifest_missing_file_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = self._neutral_package(tmp, missing=True)
            with self.assertRaises(package.PackageLoadError):
                package.discover(str(d))

    def test_other_role_gerber_header_copper_still_parses(self) -> None:
        # T5 容错：manifest role=other、kind=gerber 的铜层不得被静默排除；
        # 铜层身份仍由 %TF.FileFunction 判定。
        with tempfile.TemporaryDirectory() as tmp:
            d = self._neutral_package(tmp)
            manifest_path = d / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            for entry in manifest["files"]:
                if entry["name"] == "L01.gbr":
                    entry["role"] = "other"
                    entry["kind"] = "gerber"
            manifest_path.write_text(
                json.dumps(manifest), encoding="utf-8")
            groups = package.discover(str(d))
            self.assertEqual([Path(p).name for p in groups["gerber"]],
                             ["L01.gbr"])
            self.assertEqual([Path(p).name for p in groups["drill"]],
                             ["D01.drl"])
            pkg = package.load_package(str(d))
            pads = sum(len(layer.pads) for layer in pkg.layers.values())
            self.assertGreater(pads, 0)


class TestCopperClassification(unittest.TestCase):
    def test_copper_filenames(self) -> None:
        self.assertTrue(package.is_copper_filename("Gerber_TopLayer.GTL"))
        self.assertTrue(package.is_copper_filename("Gerber_BottomLayer.GBL"))
        self.assertTrue(package.is_copper_filename("Gerber_InnerLayer1.G1"))
        self.assertTrue(package.is_copper_filename("Gerber_InnerLayer2.G2"))

    def test_non_copper_filenames(self) -> None:
        non_copper = (
            "Gerber_TopSolderMaskLayer.GTS", "Gerber_BottomSolderMaskLayer.GBS",
            "Gerber_TopSilkscreenLayer.GTO", "Gerber_BottomSilkscreenLayer.GBO",
            "Gerber_TopPasteMaskLayer.GTP", "Gerber_DrillDrawingLayer.GDD",
            "Gerber_BoardOutlineLayer.GKO", "Gerber_DocumentLayer.GDL",
        )
        for name in non_copper:
            self.assertFalse(package.is_copper_filename(name), name)

    def test_load_package_skips_non_copper_and_records(self) -> None:
        pkg = package.load_package(str(FIXTURE))
        skipped = {s["file"]: s["reason"] for s in pkg.skipped_files}
        self.assertIn("Gerber_DrillDrawingLayer.GDD", skipped)
        self.assertIn("Gerber_TopPasteMaskLayer.GTP", skipped)
        self.assertIn("Gerber_BoardOutlineLayer.GKO", skipped)
        for reason in skipped.values():
            self.assertTrue(reason)
        # 只保留铜层；基线两张铜层 + 两份钻孔文件（共 4 个钻孔命中）照常加载。
        self.assertEqual(len(pkg.layers), 2)
        self.assertEqual(len(pkg.drills), 4)
        self.assertEqual(pkg.parse_unsupported, [])


if __name__ == "__main__":
    unittest.main()
