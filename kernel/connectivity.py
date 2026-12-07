"""kernel/connectivity.py —— W2 连通性重建（只吃 :class:`Package`）。

并查集把焊盘 / 过孔 / 走线端点聚成物理网络分组，产出 :class:`BuildResult`。

**BuildResult.stats 固定键（W2 约定，W3 按此消费；``kernel/model.py`` 冻结不改）**：

==================== ============================================================
键                   含义
==================== ============================================================
``groups``           重建出的网络分组数
``pads``             参与连通判定的焊盘总数（铜层 flash，含过孔闪片）
``vias``             钻孔命中数
``assigned_pads``   已归属到某个分组的焊盘数
``unassigned_pads``  未归属任何分组的焊盘数
``dangling_tracks``  悬空走线端点数（一端不接焊盘 / 过孔 / 其他走线）
``regions``          参与判定的区域轮廓数（DARK + CLEAR）
``matched_vias``     钻孔命中且至少对齐一层闪片的过孔数
``unmatched_drills`` 未对齐任何铜闪片的钻孔数
``copper_layers``    纳入连通判定的铜层名数
``slots``            G85 直线槽孔数
==================== ============================================================

契约缺口（model.py 未预留附加字段，按 W1 说明以实例属性绕过，不改 model）：
- ``BuildResult.dangling``: ``List[dict]``，悬空端点证据
  ``{layer, x, y, track_index, role}``。
- ``BuildResult.unsupported``: ``List[dict]``，解析层遗留 / 负片等未被
  可判定子集覆盖的标记，``{feature, file, line, message}``，交 W3 转 finding。
- ``BuildResult.drill_matches``: ``List[dict]``，每个钻孔的闪片对齐情况，
  ``{x, y, diameter, matched_layers, unmatched}``。
- ``BuildResult.copper_layers``: ``List[str]``。
- ``BuildResult.slots``: ``List[dict]``，每个 G85 直线槽的胶囊连通情况，
  ``{start, end, diameter, matched_layers}``。
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Set, Tuple

from kernel import geometry
from kernel.model import (
    BuildResult,
    Layer,
    NetGroup,
    Pad,
    PadRef,
    Package,
    POLARITY_CLEAR,
    POLARITY_DARK,
    Slot,
    Track,
    Via,
    XY,
)

# 非铜层关键字（层名小写匹配）：阻焊 / 丝印 / 钢网 / 外形 / 钻孔图等不参与
# 网络连通。
_NON_COPPER_KEYWORDS = (
    "silkscreen", "mask", "paste", "outline", "cutout", "drawing",
    "drill", "dimension", "stiffener", "property", "component", "legend",
)


def is_copper_layer(layer: Layer) -> bool:
    """判定一张层是否为铜层（参与网络重建）。"""
    fn = (layer.file_function or "").lower()
    if fn:
        return "copper" in fn
    name = layer.name.lower()
    return not any(k in name for k in _NON_COPPER_KEYWORDS)


class _UnionFind:
    def __init__(self) -> None:
        self._parent: Dict[str, str] = {}

    def find(self, node: str) -> str:
        self._parent.setdefault(node, node)
        root = node
        while self._parent[root] != root:
            root = self._parent[root]
        while self._parent[node] != root:
            self._parent[node], node = root, self._parent[node]
        return root

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self._parent[ra] = rb


def _track_segments(track: Track) -> List[Tuple[XY, XY]]:
    """走线拆成直线段列表：直线原样；圆弧按 G75 语义离散成折线段。"""
    if not track.is_arc:
        return [(track.start, track.end)]
    poly = geometry.arc_polyline(track.start, track.end, track.center,
                                 bool(track.clockwise))
    return list(zip(poly[:-1], poly[1:]))


def _point_in_regions(point: XY, regions: List[object]) -> bool:
    for region in regions:
        if geometry.point_in_polygon(point, region.vertices):
            return True
    return False


def build(package: Package, tolerance: Optional[Dict[str, float]] = None) -> BuildResult:
    """从 :class:`Package` 重建物理网络。

    ``tolerance`` 取 policy 的 ``tolerance`` 子集：``endpoint_snap`` /
    ``track_join`` / ``track_over_pad``；缺省用保守默认值。
    """
    tol = tolerance or {}
    snap = tol.get("endpoint_snap", 0.02)
    join = tol.get("track_join", 0.02)
    over_pad = tol.get("track_over_pad", 0.02)

    copper = [layer for layer in package.layers.values() if is_copper_layer(layer)]
    uf = _UnionFind()

    pad_nodes: List[Dict[str, object]] = []
    pad_by_key: Dict[str, Dict[str, object]] = {}
    via_nodes: List[Dict[str, object]] = []
    trk_nodes: Dict[str, Dict[str, object]] = {}
    pad_grids: Dict[str, geometry.SpatialGrid] = {}
    trk_grids: Dict[str, geometry.SpatialGrid] = {}
    tracks_by_layer: Dict[str, List[Track]] = {l.name: l.tracks for l in copper}

    unsupported: List[Dict[str, object]] = []
    drill_matches: List[Dict[str, object]] = []

    # 解析层遗留 / 负片标记：显式收集，交 W3 阻塞，不许静默丢弃。
    for warning in package.warnings:
        unsupported.append({
            "feature": warning.kind,
            "file": warning.file,
            "line": warning.line,
            "message": warning.message,
        })
    for layer in package.layers.values():
        if layer.legacy_ipneg:
            unsupported.append({
                "feature": "legacy-ipneg",
                "file": layer.source_file,
                "line": None,
                "message": ("layer carries deprecated %IPNEG; negative geometry "
                            "is outside the decidable subset"),
            })
        if layer.is_negative:
            unsupported.append({
                "feature": "negative-layer-geometry",
                "file": layer.source_file,
                "line": None,
                "message": ("layer polarity is Negative (FilePolarity); island / "
                            "relief geometry is outside the decidable subset"),
            })

    # ------------------------------------------------------------------
    # 1) 建节点：焊盘 / 过孔 / 走线端点
    # ------------------------------------------------------------------
    for layer in copper:
        pad_grid = geometry.SpatialGrid(cell_size=max(snap, 0.5))
        trk_grid = geometry.SpatialGrid(cell_size=max(join, 0.5))
        pad_grids[layer.name] = pad_grid
        trk_grids[layer.name] = trk_grid

        for idx, pad in enumerate(layer.pads):
            key = f"P:{layer.name}:{idx}"
            rec = {
                "key": key, "layer": layer.name, "index": idx, "pad": pad,
                "x": pad.x, "y": pad.y,
            }
            pad_nodes.append(rec)
            pad_by_key[key] = rec
            pad_grid.insert_point(key, (pad.x, pad.y))

        for seg_idx, track in enumerate(layer.tracks):
            start_key = f"T:{layer.name}:{seg_idx}:0"
            end_key = f"T:{layer.name}:{seg_idx}:1"
            trk_nodes[start_key] = {
                "key": start_key, "layer": layer.name, "seg": seg_idx, "end": 0,
                "x": track.start[0], "y": track.start[1], "track": track,
            }
            trk_nodes[end_key] = {
                "key": end_key, "layer": layer.name, "seg": seg_idx, "end": 1,
                "x": track.end[0], "y": track.end[1], "track": track,
            }
            # 一条走线本身连通：起终点节点并入同一集合。
            uf.union(start_key, end_key)
            for a, b in _track_segments(track):
                trk_grid.insert_segment(str(seg_idx), a, b)

    # 解析层保留重复坐标命中；连通层按位置去重，避免同一孔被计成多个过孔。
    deduped_drills: List[Via] = []
    for via in package.drills:
        if not any(math.hypot(via.x - d.x, via.y - d.y) <= snap
                   for d in deduped_drills):
            deduped_drills.append(via)

    for v_idx, via in enumerate(deduped_drills):
        key = f"V:{v_idx}"
        via_nodes.append({"key": key, "via": via, "x": via.x, "y": via.y})

    slot_nodes: List[Dict[str, object]] = []
    for s_idx, slot in enumerate(package.slots):
        slot_nodes.append({"key": f"S:{s_idx}", "slot": slot})

    # ------------------------------------------------------------------
    # 2) 同层：走线 ↔ 走线相接（拐点 / 端点 / T 型 / 相交）
    # ------------------------------------------------------------------
    for layer in copper:
        grid = trk_grids[layer.name]
        segments: Dict[int, List[Tuple[XY, XY]]] = {
            i: _track_segments(t) for i, t in enumerate(layer.tracks)
        }
        seen: Set[Tuple[int, int]] = set()
        for seg_idx, segs in segments.items():
            for a, b in segs:
                for other in grid.query_segment(a, b, join):
                    o_idx = int(other)
                    if o_idx == seg_idx:
                        continue
                    pair = (min(seg_idx, o_idx), max(seg_idx, o_idx))
                    if pair in seen:
                        continue
                    seen.add(pair)
                    for c, d in segments[o_idx]:
                        if geometry.segments_contact(a, b, c, d, join):
                            uf.union(f"T:{layer.name}:{seg_idx}:0",
                                     f"T:{layer.name}:{o_idx}:0")
                            break

    # ------------------------------------------------------------------
    # 3) 同层：走线端点吸附焊盘；走线中途压焊盘
    # ------------------------------------------------------------------
    for node in trk_nodes.values():
        layer_name = node["layer"]
        p = (node["x"], node["y"])
        for pad_key in pad_grids[layer_name].query_point(p, snap):
            pad_rec = pad_by_key[pad_key]
            pad: Pad = pad_rec["pad"]  # type: ignore[assignment]
            radius = geometry.aperture_max_radius(pad.aperture)
            if math.hypot(p[0] - pad.x, p[1] - pad.y) <= snap + radius * 0.5:
                uf.union(node["key"], pad_key)

    for pad_rec in pad_nodes:
        pad: Pad = pad_rec["pad"]  # type: ignore[assignment]
        layer_name = pad_rec["layer"]
        for trk_key in trk_grids[layer_name].query_segment(
                (pad.x, pad.y), (pad.x, pad.y), over_pad):
            seg_idx = int(trk_key)
            track = tracks_by_layer[layer_name][seg_idx]
            for a, b in _track_segments(track):
                if geometry.distance_point_segment(
                        (pad.x, pad.y), a, b) <= over_pad + track.width / 2.0:
                    uf.union(pad_rec["key"], f"T:{layer_name}:{seg_idx}:0")
                    break

    # ------------------------------------------------------------------
    # 4) 区域铜：DARK 区域内焊盘 / 端点互连通；CLEAR 区域按挖孔处理
    # ------------------------------------------------------------------
    for layer in copper:
        dark = [r for r in layer.regions if r.polarity == POLARITY_DARK]
        clear = [r for r in layer.regions if r.polarity == POLARITY_CLEAR]
        if not dark:
            continue
        region_node = f"R:{layer.name}:{len(dark)}"
        for pad_rec in pad_nodes:
            if pad_rec["layer"] != layer.name:
                continue
            pt = (pad_rec["x"], pad_rec["y"])
            if _point_in_regions(pt, dark) and not _point_in_regions(pt, clear):
                uf.union(pad_rec["key"], region_node)
        for node in trk_nodes.values():
            if node["layer"] != layer.name:
                continue
            pt = (node["x"], node["y"])
            if _point_in_regions(pt, dark) and not _point_in_regions(pt, clear):
                uf.union(node["key"], region_node)

    # ------------------------------------------------------------------
    # 5) 跨层：钻孔命中 ↔ 各层闪片对齐，合成过孔并回填层名
    # ------------------------------------------------------------------
    for v_idx, via in enumerate(deduped_drills):
        key = f"V:{v_idx}"
        matched: List[Dict[str, object]] = []
        for pad_rec in pad_nodes:
            pad: Pad = pad_rec["pad"]  # type: ignore[assignment]
            if math.hypot(via.x - pad.x, via.y - pad.y) <= snap + via.diameter / 2.0:
                uf.union(key, pad_rec["key"])
                matched.append({"layer": pad_rec["layer"], "pad_index": pad_rec["index"]})
        matched_layers = sorted({m["layer"] for m in matched})
        if matched_layers:
            via.top_layer = matched_layers[0]
            via.bottom_layer = matched_layers[-1]
        drill_matches.append({
            "x": via.x, "y": via.y, "diameter": via.diameter,
            "matched_layers": matched_layers,
            "unmatched": not matched_layers,
            "plated": getattr(via, "plated", True),
        })

    # ------------------------------------------------------------------
    # 5b) 槽孔（长圆孔）↔ 焊盘 / 走线端点：落在胶囊内即与槽连通。
    # 槽为通孔，跨层由槽节点并入各层闪片实现，与过孔同口径。
    # ------------------------------------------------------------------
    slot_matches: List[Dict[str, object]] = []
    for s_idx, slot in enumerate(package.slots):
        key = f"S:{s_idx}"
        radius = slot.diameter / 2.0
        matched_layers: Set[str] = set()
        for pad_rec in pad_nodes:
            pad: Pad = pad_rec["pad"]  # type: ignore[assignment]
            if geometry.point_in_capsule(
                    (pad.x, pad.y), slot.start, slot.end, radius, snap):
                uf.union(key, pad_rec["key"])
                matched_layers.add(str(pad_rec["layer"]))
        for node in trk_nodes.values():
            if geometry.point_in_capsule(
                    (node["x"], node["y"]), slot.start, slot.end, radius, snap):
                uf.union(key, node["key"])
                matched_layers.add(str(node["layer"]))
        if matched_layers:
            slot.top_layer = sorted(matched_layers)[0]
            slot.bottom_layer = sorted(matched_layers)[-1]
        slot_matches.append({
            "start": list(slot.start), "end": list(slot.end),
            "diameter": slot.diameter,
            "matched_layers": sorted(matched_layers),
        })

    # ------------------------------------------------------------------
    # 6) 悬空走线端点：根内无焊盘 / 过孔 / 其他走线端点
    # ------------------------------------------------------------------
    pad_roots = {uf.find(n["key"]) for n in pad_nodes}
    via_roots = {uf.find(n["key"]) for n in via_nodes}
    slot_roots = {uf.find(n["key"]) for n in slot_nodes}
    trk_root_segs: Dict[str, Set[int]] = {}
    for key, node in trk_nodes.items():
        root = uf.find(key)
        trk_root_segs.setdefault(root, set()).add(node["seg"])

    dangling: List[Dict[str, object]] = []
    for key, node in trk_nodes.items():
        root = uf.find(key)
        if not (root in pad_roots or root in via_roots or root in slot_roots
                or len(trk_root_segs[root]) > 1):
            dangling.append({
                "layer": node["layer"], "x": node["x"], "y": node["y"],
                "track_index": node["seg"], "role": "track_end",
            })

    # ------------------------------------------------------------------
    # 7) 汇总分组
    # ------------------------------------------------------------------
    groups_by_root: Dict[str, List[Dict[str, object]]] = {}
    for pad_rec in pad_nodes:
        root = uf.find(pad_rec["key"])
        groups_by_root.setdefault(root, []).append(pad_rec)

    root_labels = sorted(groups_by_root.keys())
    label_of_root = {root: f"G{i}" for i, root in enumerate(root_labels)}

    groups: List[NetGroup] = []
    pad_assignment: Dict[str, str] = {}
    for root, recs in groups_by_root.items():
        label = label_of_root[root]
        refs: List[PadRef] = []
        for rec in recs:
            pad: Pad = rec["pad"]  # type: ignore[assignment]
            ref = PadRef(
                layer=str(rec["layer"]),
                x=float(rec["x"]),  # type: ignore[arg-type]
                y=float(rec["y"]),  # type: ignore[arg-type]
                aperture_code=pad.aperture.code,
                pad_index=rec["index"],  # type: ignore[arg-type]
            )
            refs.append(ref)
            pad_assignment[f"{rec['layer']}:{rec['index']}"] = label
        groups.append(NetGroup(root=label, pads=refs))
    groups.sort(key=lambda g: g.root)

    unmatched = sum(1 for m in drill_matches if m["unmatched"])
    stats: Dict[str, int] = {
        "groups": len(groups),
        "pads": len(pad_nodes),
        "vias": len(via_nodes),
        "assigned_pads": len(pad_assignment),
        "unassigned_pads": len(pad_nodes) - len(pad_assignment),
        "dangling_tracks": len(dangling),
        "regions": sum(len(layer.regions) for layer in copper),
        "matched_vias": len(via_nodes) - unmatched,
        "unmatched_drills": unmatched,
        "copper_layers": len(copper),
        "slots": len(package.slots),
    }

    result = BuildResult(groups=groups, pad_assignment=pad_assignment, stats=stats)
    # 附加字段（见模块 docstring；model.py 冻结不改，以实例属性绕过）。
    result.dangling = dangling  # type: ignore[attr-defined]
    result.unsupported = unsupported  # type: ignore[attr-defined]
    result.drill_matches = drill_matches  # type: ignore[attr-defined]
    result.copper_layers = [l.name for l in copper]  # type: ignore[attr-defined]
    result.slots = slot_matches  # type: ignore[attr-defined]
    return result
