"""W1 Gerber 形式钻孔解析自测：合成 PTH/NPTH 文件 + 包装配留痕。"""

import tempfile
import unittest
from pathlib import Path

from kernel import package
from kernel.gerber_drill import (
    is_gerber_drill_file,
    parse_gerber_drill,
)
from kernel.model import UnsupportedFeature

PTH_TEXT = "\n".join([
    "%FSLAX46Y46*%",
    "%MOMM*%",
    "%TF.FileFunction,Plated,1,4,PTH,Mixed*%",
    "%ADD10C,0.400000*%",
    "G54D10*",
    "X100000Y200000D03*",
    "X300000Y400000D03*",
    "M02*",
])

NPTH_TEXT = "\n".join([
    "%FSLAX46Y46*%",
    "%MOMM*%",
    "%TF.FileFunction,NonPlated,1,4,NPTH*%",
    "%ADD11C,0.700000*%",
    "G54D11*",
    "X500000Y600000D03*",
    "M02*",
])


class TestParseGerberDrill(unittest.TestCase):
    def test_pth_flashes_become_plated_hits(self) -> None:
        result = parse_gerber_drill(PTH_TEXT, source_name="PTH.gbr")
        self.assertEqual(len(result.hits), 2)
        self.assertTrue(result.plated)
        for hit in result.hits:
            self.assertTrue(hit.plated)
            self.assertAlmostEqual(hit.diameter, 0.4, places=4)
        self.assertAlmostEqual(result.hits[0].x, 0.1, places=3)
        self.assertAlmostEqual(result.hits[0].y, 0.2, places=3)
        self.assertAlmostEqual(result.hits[1].x, 0.3, places=3)
        self.assertAlmostEqual(result.hits[1].y, 0.4, places=3)

    def test_npth_flashes_become_non_plated_hits(self) -> None:
        result = parse_gerber_drill(NPTH_TEXT, source_name="NPTH.gbr")
        self.assertEqual(len(result.hits), 1)
        self.assertFalse(result.plated)
        self.assertFalse(result.hits[0].plated)
        self.assertAlmostEqual(result.hits[0].diameter, 0.7, places=4)

    def test_non_circle_aperture_unsupported(self) -> None:
        text = "\n".join([
            "%FSLAX46Y46*%",
            "%MOMM*%",
            "%TF.FileFunction,Plated,1,4,PTH*%",
            "%ADD10R,0.4X0.4*%",
            "G54D10*",
            "X100000Y200000D03*",
            "M02*",
        ])
        with self.assertRaises(UnsupportedFeature) as ctx:
            parse_gerber_drill(text, source_name="syn.gbr")
        self.assertEqual(ctx.exception.feature, "gerber-drill-aperture")

    def test_g85_slot_unsupported(self) -> None:
        text = "\n".join([
            "%FSLAX46Y46*%",
            "%MOMM*%",
            "%TF.FileFunction,Plated,1,4,PTH*%",
            "%ADD10C,0.3*%",
            "G54D10*",
            "X100000Y200000G85X300000Y200000*",
            "M02*",
        ])
        with self.assertRaises(UnsupportedFeature) as ctx:
            parse_gerber_drill(text, source_name="syn.gbr")
        self.assertEqual(ctx.exception.feature, "gerber-drill-slot")


class TestPackageRouting(unittest.TestCase):
    def test_gerber_drills_route_into_drills_with_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "PTH.gbr").write_text(PTH_TEXT, encoding="utf-8")
            (d / "NPTH.gbr").write_text(NPTH_TEXT, encoding="utf-8")
            self.assertTrue(is_gerber_drill_file(str(d / "PTH.gbr")))
            self.assertTrue(is_gerber_drill_file(str(d / "NPTH.gbr")))

            groups = package.discover(str(d))
            self.assertEqual([Path(p).name for p in groups["drill"]],
                             ["NPTH.gbr", "PTH.gbr"])
            self.assertEqual(groups["gerber"], [])

            pkg = package.load_package(str(d))
            self.assertEqual(len(pkg.drills), 3)
            plated = [v for v in pkg.drills if v.plated]
            npth = [v for v in pkg.drills if not v.plated]
            self.assertEqual(len(plated), 2)
            self.assertEqual(len(npth), 1)
            self.assertEqual(pkg.metadata["gerber_drills"], "3")
            self.assertIn("PTH.gbr", pkg.metadata["gerber_drill_files"])
            self.assertIn("NPTH.gbr", pkg.metadata["gerber_drill_files"])


if __name__ == "__main__":
    unittest.main()
