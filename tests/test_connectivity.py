"""W2 connectivity 自测：并查集连通、跨层过孔、区域铜、悬空端点、性能不退化。"""

import random
import time
import unittest
from pathlib import Path

from kernel import connectivity
from kernel.model import (
    Aperture,
    Layer,
    Package,
    Pad,
    POLARITY_DARK,
    Region,
    Slot,
    Track,
    Via,
)
from kernel import package as package_mod

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURE = REPO_ROOT / "fixtures" / "blink" / "out"


def _circle_ap(code: int = 10, diameter: float = 0.6) -> Aperture:
    return Aperture(code=code, kind="C", params=(diameter,))


def _pad(x: float, y: float, layer: str) -> Pad:
    return Pad(x=x, y=y, aperture=_circle_ap(), layer=layer)


def _track(a, b, layer: str, width: float = 0.254) -> Track:
    return Track(start=a, end=b, width=width, layer=layer)


class TestBaselineConnect(unittest.TestCase):
    def test_baseline_rebuilds_three_nets(self) -> None:
        pkg = package_mod.load_package(str(FIXTURE))
        result = connectivity.build(pkg)
        self.assertEqual(result.stats["groups"], 3)
        self.assertEqual(result.stats["vias"], 2)
        self.assertEqual(result.stats["dangling_tracks"], 0)
        self.assertEqual(result.stats["unmatched_drills"], 0)
        self.assertEqual(len(result.groups), 3)
        for match in result.drill_matches:
            self.assertEqual(set(match["matched_layers"]),
                             {"TopLayer", "BottomLayer"})

    def test_baseline_group_pads(self) -> None:
        pkg = package_mod.load_package(str(FIXTURE))
        result = connectivity.build(pkg)
        by_root = {g.root: [(r.layer, round(r.x, 4), round(r.y, 4)) for r in g.pads]
                   for g in result.groups}
        # CTRL 组：J1.1 + R1.1
        ctrl = [v for v in by_root.values() if any(
            abs(x - 1.27) < 0.01 and abs(y - 3.81) < 0.01 for _, x, y in v)]
        self.assertEqual(len(ctrl), 1)


class TestSyntheticConnect(unittest.TestCase):
    def test_track_links_two_pads(self) -> None:
        layer = Layer(name="TopLayer", pads=[_pad(0, 0, "TopLayer"),
                                             _pad(2, 0, "TopLayer")],
                      tracks=[_track((0, 0), (2, 0), "TopLayer")])
        pkg = Package(layers={"TopLayer": layer})
        result = connectivity.build(pkg)
        self.assertEqual(result.stats["groups"], 1)
        self.assertEqual(len(result.groups[0].pads), 2)

    def test_dangling_endpoint_detected(self) -> None:
        layer = Layer(name="TopLayer", pads=[],
                      tracks=[_track((0, 0), (1, 0), "TopLayer")])
        pkg = Package(layers={"TopLayer": layer})
        result = connectivity.build(pkg)
        self.assertEqual(result.stats["dangling_tracks"], 2)
        self.assertEqual(len(result.dangling), 2)

    def test_dark_region_union(self) -> None:
        region = Region(vertices=[(0, 0), (3, 0), (3, 3), (0, 3), (0, 0)],
                        polarity=POLARITY_DARK)
        layer = Layer(name="TopLayer",
                      pads=[_pad(1, 1, "TopLayer"), _pad(2, 2, "TopLayer")],
                      tracks=[], regions=[region])
        pkg = Package(layers={"TopLayer": layer})
        result = connectivity.build(pkg)
        self.assertEqual(result.stats["groups"], 1)

    def test_unmatched_drill(self) -> None:
        pkg = Package(layers={}, drills=[Via(x=5.0, y=5.0, diameter=0.3)])
        result = connectivity.build(pkg)
        self.assertEqual(result.stats["unmatched_drills"], 1)
        self.assertTrue(result.drill_matches[0]["unmatched"])

    def test_two_layer_via_match(self) -> None:
        top = Layer(name="TopLayer", pads=[_pad(1, 1, "TopLayer")])
        bottom = Layer(name="BottomLayer", pads=[_pad(1, 1, "BottomLayer")])
        pkg = Package(layers={"TopLayer": top, "BottomLayer": bottom},
                      drills=[Via(x=1.0, y=1.0, diameter=0.3)])
        result = connectivity.build(pkg)
        self.assertEqual(result.stats["matched_vias"], 1)
        self.assertEqual(result.groups[0].pads[0].layer, "TopLayer")

    def test_slot_links_pads_at_both_ends(self) -> None:
        slot = Slot(start=(0.0, 0.0), end=(3.0, 0.0), diameter=0.6)
        top = Layer(name="TopLayer",
                    pads=[_pad(0.0, 0.0, "TopLayer"), _pad(3.0, 0.0, "TopLayer")])
        pkg = Package(layers={"TopLayer": top}, slots=[slot])
        result = connectivity.build(pkg)
        self.assertEqual(result.stats["groups"], 1)
        self.assertEqual(len(result.groups[0].pads), 2)
        self.assertEqual(len(result.slots), 1)
        self.assertEqual(result.slots[0]["matched_layers"], ["TopLayer"])

    def test_slot_connects_cross_layer_pads(self) -> None:
        slot = Slot(start=(1.0, 1.0), end=(1.0, 1.0), diameter=0.6)
        top = Layer(name="TopLayer", pads=[_pad(1.0, 1.0, "TopLayer")])
        bottom = Layer(name="BottomLayer", pads=[_pad(1.0, 1.0, "BottomLayer")])
        pkg = Package(layers={"TopLayer": top, "BottomLayer": bottom}, slots=[slot])
        result = connectivity.build(pkg)
        self.assertEqual(result.stats["groups"], 1)
        self.assertEqual(len(result.groups[0].pads), 2)


class TestPerformance(unittest.TestCase):
    def test_fifty_thousand_tracks_no_quadratic_blowup(self) -> None:
        rng = random.Random(20261204)
        tracks = []
        for _ in range(50_000):
            x1, y1 = rng.uniform(0, 100), rng.uniform(0, 100)
            x2, y2 = rng.uniform(0, 100), rng.uniform(0, 100)
            tracks.append(_track((x1, y1), (x2, y2), "TopLayer"))
        layer = Layer(name="TopLayer", pads=[], tracks=tracks)
        pkg = Package(layers={"TopLayer": layer})
        start = time.perf_counter()
        result = connectivity.build(pkg)
        elapsed = time.perf_counter() - start
        # 5 万条随机线段：网格索引下应在秒级完成（阈值留余量）。
        self.assertLess(elapsed, 15.0)
        print(f"\n50k tracks build elapsed: {elapsed:.3f}s")


if __name__ == "__main__":
    unittest.main()
