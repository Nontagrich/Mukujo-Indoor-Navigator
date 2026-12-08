#!/usr/bin/env python3
"""Build routing graph from a manually drawn walkway line shapefile."""

from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter, defaultdict, deque
from pathlib import Path
from typing import Any

import geopandas as gpd
from shapely.geometry import GeometryCollection, LineString, MultiLineString, Point, shape
from shapely.ops import unary_union


ROOT = Path(__file__).resolve().parents[1]
NODES_PATH = ROOT / "data_routing" / "routing_nodes.geojson"
EDGES_PATH = ROOT / "data_routing" / "routing_edges.geojson"
UNITS_PATH = ROOT / "data_processed" / "units.geojson"


def load_fc(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_fc(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def line_parts(geom) -> list[LineString]:
    if geom is None or geom.is_empty:
        return []
    if isinstance(geom, LineString):
        return [geom] if geom.length > 0 else []
    if isinstance(geom, MultiLineString):
        return [part for part in geom.geoms if part.length > 0]
    if isinstance(geom, GeometryCollection):
        parts: list[LineString] = []
        for item in geom.geoms:
            parts.extend(line_parts(item))
        return parts
    return []


def representative_coord(feature: dict[str, Any]) -> list[float] | None:
    if not feature.get("geometry"):
        return None
    geom = shape(feature["geometry"])
    if geom.is_empty:
        return None
    if not geom.is_valid:
        geom = geom.buffer(0)
    point = geom.representative_point() if geom.geom_type in {"Polygon", "MultiPolygon"} else geom.centroid
    return [float(point.x), float(point.y)]


def is_unnamed_unit(feature: dict[str, Any]) -> bool:
    return str(feature.get("properties", {}).get("name", "")).strip().lower().startswith("unnamed")


def haversine_m(a: list[float], b: list[float]) -> float:
    lon1, lat1 = math.radians(a[0]), math.radians(a[1])
    lon2, lat2 = math.radians(b[0]), math.radians(b[1])
    dlon = lon2 - lon1
    dlat = lat2 - lat1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 6371008.8 * 2 * math.asin(math.sqrt(h))


def line_length_m(coords: list[list[float]]) -> float:
    return sum(haversine_m(coords[idx], coords[idx + 1]) for idx in range(len(coords) - 1))


def coord_key(coord: list[float]) -> tuple[int, int]:
    return (round(coord[0] * 10_000_000), round(coord[1] * 10_000_000))


def render_props(level: str | None) -> dict[str, Any]:
    return {
        "floor_z": 0.0,
        "extrude_height": 0.0,
        "min_zoom": 17,
        "label_priority": 0,
        "render_order": 100,
        "display_color": "#E24A33",
        "outline_color": "#766F66",
        "is_selectable": False,
        "is_searchable": False,
    }


def next_numeric_id(features: list[dict[str, Any]], prefix: str) -> int:
    next_num = 1
    pattern = re.compile(rf"{re.escape(prefix)}(\d+)$")
    for feature in features:
        match = pattern.match(feature["properties"].get("id", ""))
        if match:
            next_num = max(next_num, int(match.group(1)) + 1)
    return next_num


def build_graph(route_path: Path, stitch_tolerance_m: float = 0.75) -> dict[str, Any]:
    nodes_fc = load_fc(NODES_PATH)
    edges_fc = load_fc(EDGES_PATH)
    units_fc = load_fc(UNITS_PATH)

    old_nodes = nodes_fc["features"]
    units = units_fc["features"]

    unnamed_unit_ids = {unit["properties"]["id"] for unit in units if is_unnamed_unit(unit)}

    unit_nodes = [
        json.loads(json.dumps(node, ensure_ascii=False))
        for node in old_nodes
        if node["properties"].get("type") == "unit_inside_node"
        and node["properties"].get("source_feature_id") not in unnamed_unit_ids
    ]
    unit_node_by_unit = {
        node["properties"].get("source_feature_id"): node
        for node in unit_nodes
        if node["properties"].get("source_feature_id")
    }

    next_node_num = next_numeric_id(old_nodes, "node_")
    for unit in units:
        if is_unnamed_unit(unit):
            unit["properties"]["routing_excluded"] = True
            unit["properties"]["routing_exclusion_reason"] = "unnamed_unit_route_removed"
            unit["properties"]["nearest_route_node_id"] = None
            unit["properties"]["entrance_node_id"] = None
            unit["properties"]["front_node_id"] = None
            unit["properties"]["is_searchable"] = False
            continue
        unit_id = unit["properties"]["id"]
        if unit_id in unit_node_by_unit:
            continue
        coord = representative_coord(unit)
        if coord is None:
            continue
        node_id = f"node_{next_node_num:04d}"
        next_node_num += 1
        unit_node_by_unit[unit_id] = {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": coord},
            "properties": {
                "id": node_id,
                "level": unit["properties"].get("level"),
                "type": "unit_inside_node",
                "connects_to": [],
                "accessible": True,
                "source_feature_id": unit_id,
                "source": "generated_manual_route_import",
                **render_props(unit["properties"].get("level")),
            },
        }
        unit_nodes.append(unit_node_by_unit[unit_id])

    if not unit_nodes:
        raise RuntimeError("No unit_inside_node features are available.")

    ref_lon = sum(node["geometry"]["coordinates"][0] for node in unit_nodes) / len(unit_nodes)
    ref_lat = sum(node["geometry"]["coordinates"][1] for node in unit_nodes) / len(unit_nodes)
    meters_per_deg_lat = 111_320.0
    meters_per_deg_lon = meters_per_deg_lat * math.cos(math.radians(ref_lat))

    def project(coord: list[float]) -> tuple[float, float]:
        return (
            (coord[0] - ref_lon) * meters_per_deg_lon,
            (coord[1] - ref_lat) * meters_per_deg_lat,
        )

    gdf = gpd.read_file(route_path)
    if gdf.empty:
        raise RuntimeError(f"{route_path} has no features.")
    if gdf.crs and str(gdf.crs).upper() not in {"EPSG:4326", "WGS 84"}:
        gdf = gdf.to_crs("EPSG:4326")

    route_geoms = [geom for geom in gdf.geometry if geom is not None and not geom.is_empty]
    route_parts = line_parts(unary_union(route_geoms))
    if not route_parts:
        raise RuntimeError(f"{route_path} has no usable LineString geometry.")

    new_nodes = []
    for node in unit_node_by_unit.values():
        node["properties"]["type"] = "unit_inside_node"
        node["properties"]["connects_to"] = []
        new_nodes.append(node)

    node_by_key = {coord_key(node["geometry"]["coordinates"]): node["properties"]["id"] for node in new_nodes}
    node_coords = {node["properties"]["id"]: node["geometry"]["coordinates"] for node in new_nodes}
    node_levels = {node["properties"]["id"]: node["properties"].get("level") for node in new_nodes}

    def add_route_node(coord: list[float], source_id: str) -> str:
        nonlocal next_node_num
        key = coord_key(coord)
        if key in node_by_key:
            return node_by_key[key]
        node_id = f"node_{next_node_num:04d}"
        next_node_num += 1
        clean_coord = [float(coord[0]), float(coord[1])]
        node = {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": clean_coord},
            "properties": {
                "id": node_id,
                "level": "0",
                "type": "walkway_node",
                "connects_to": [],
                "accessible": True,
                "source_feature_id": source_id,
                "source": f"{route_path.stem}_shp_manual_route",
                **render_props("0"),
            },
        }
        new_nodes.append(node)
        node_by_key[key] = node_id
        node_coords[node_id] = clean_coord
        node_levels[node_id] = "0"
        return node_id

    insert_measures: dict[int, set[float]] = defaultdict(set)
    unit_projection: dict[str, tuple[int, float, float]] = {}

    for unit_id, unit_node in unit_node_by_unit.items():
        point = Point(unit_node["geometry"]["coordinates"])
        unit_xy = project(unit_node["geometry"]["coordinates"])
        best: tuple[int, float, float] | None = None
        for idx, line in enumerate(route_parts):
            measure = line.project(point)
            projected = line.interpolate(measure)
            projected_xy = project([float(projected.x), float(projected.y)])
            distance_m = math.hypot(projected_xy[0] - unit_xy[0], projected_xy[1] - unit_xy[1])
            if best is None or distance_m < best[2]:
                best = (idx, round(measure, 12), distance_m)
        if best is None:
            continue
        insert_measures[best[0]].add(best[1])
        unit_projection[unit_id] = best

    new_edges: list[dict[str, Any]] = []
    edge_pairs: set[tuple[str, str, str]] = set()
    next_edge_num = 1

    def add_edge(from_id: str, to_id: str, edge_type: str, coords: list[list[float]], hint: str) -> str | None:
        nonlocal next_edge_num
        if from_id == to_id:
            return None
        key = (min(from_id, to_id), max(from_id, to_id), edge_type)
        if key in edge_pairs:
            return None
        edge_pairs.add(key)
        edge_id = f"edge_{next_edge_num:04d}"
        next_edge_num += 1
        from_level = node_levels.get(from_id)
        to_level = node_levels.get(to_id)
        distance_m = max(line_length_m(coords), 0.1)
        new_edges.append(
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": coords},
                "properties": {
                    "id": edge_id,
                    "from": from_id,
                    "to": to_id,
                    "level": from_level if from_level == to_level else None,
                    "from_level": from_level,
                    "to_level": to_level,
                    "distance_m": round(distance_m, 3),
                    "cost": round(distance_m, 3),
                    "type": edge_type,
                    "mode": "walk",
                    "bidirectional": True,
                    "accessible": True,
                    "oneway": False,
                    "instruction_hint": hint,
                    "source": f"{route_path.stem}_shp_route_prototype",
                    **render_props(from_level if from_level == to_level else None),
                },
            }
        )
        return edge_id

    projection_node_by_unit: dict[str, str] = {}
    route_node_ids: set[str] = set()

    for idx, line in enumerate(route_parts):
        measures = {0.0, round(line.length, 12)}
        for coord in line.coords:
            measures.add(round(line.project(Point(coord)), 12))
        measures.update(insert_measures.get(idx, set()))
        ordered = sorted(measures)
        measure_node: dict[float, str] = {}
        for measure in ordered:
            point = line.interpolate(measure)
            node_id = add_route_node([float(point.x), float(point.y)], f"{route_path.stem}_line_{idx + 1}")
            measure_node[measure] = node_id
            route_node_ids.add(node_id)
        for start, end in zip(ordered, ordered[1:]):
            if abs(end - start) < 1e-12:
                continue
            from_id = measure_node[start]
            to_id = measure_node[end]
            add_edge(
                from_id,
                to_id,
                "walkway",
                [node_coords[from_id], node_coords[to_id]],
                f"walk along manual {route_path.stem} route",
            )
        for unit_id, projection in unit_projection.items():
            line_idx, measure, _ = projection
            if line_idx == idx and measure in measure_node:
                projection_node_by_unit[unit_id] = measure_node[measure]

    # Stitch tiny route-node gaps only when the user likely snapped visually but not topologically.
    # Add only one shortest connector per component merge, rather than connecting every nearby node pair.
    def route_components() -> list[list[str]]:
        route_adjacency: dict[str, set[str]] = defaultdict(set)
        for edge in new_edges:
            if edge["properties"].get("type") != "walkway":
                continue
            from_id = edge["properties"]["from"]
            to_id = edge["properties"]["to"]
            if from_id in route_node_ids and to_id in route_node_ids:
                route_adjacency[from_id].add(to_id)
                route_adjacency[to_id].add(from_id)

        seen: set[str] = set()
        components: list[list[str]] = []
        for node_id in route_node_ids:
            if node_id in seen:
                continue
            queue = deque([node_id])
            seen.add(node_id)
            component = []
            while queue:
                current = queue.popleft()
                component.append(current)
                for neighbor in route_adjacency.get(current, set()):
                    if neighbor not in seen:
                        seen.add(neighbor)
                        queue.append(neighbor)
            components.append(component)
        return components

    while True:
        components = route_components()
        if len(components) <= 1:
            break

        best_pair: tuple[float, str, str] | None = None
        for idx, first_group in enumerate(components):
            for second_group in components[idx + 1:]:
                for first_id in first_group:
                    first_xy = project(node_coords[first_id])
                    for second_id in second_group:
                        second_xy = project(node_coords[second_id])
                        distance = math.hypot(first_xy[0] - second_xy[0], first_xy[1] - second_xy[1])
                        if distance > stitch_tolerance_m:
                            continue
                        if best_pair is None or distance < best_pair[0]:
                            best_pair = (distance, first_id, second_id)

        if best_pair is None:
            break

        _, first_id, second_id = best_pair
        add_edge(
            first_id,
            second_id,
            "walkway",
            [node_coords[first_id], node_coords[second_id]],
            f"stitch small gap in manual {route_path.stem} route",
        )

    for unit in units:
        if is_unnamed_unit(unit):
            continue
        unit_id = unit["properties"]["id"]
        unit_node = unit_node_by_unit.get(unit_id)
        route_node_id = projection_node_by_unit.get(unit_id)
        if not unit_node or not route_node_id:
            unit["properties"]["routing_excluded"] = True
            unit["properties"]["routing_exclusion_reason"] = "no_manual_route_projection"
            continue
        unit_node_id = unit_node["properties"]["id"]
        add_edge(
            unit_node_id,
            route_node_id,
            "unit_entrance",
            [node_coords[unit_node_id], node_coords[route_node_id]],
            f"connect {unit_id} to {route_path.stem} route",
        )
        unit["properties"]["routing_excluded"] = False
        unit["properties"].pop("routing_exclusion_reason", None)
        unit["properties"]["inside_node_id"] = unit_node_id
        unit["properties"]["front_node_id"] = unit_node_id
        unit["properties"]["entrance_node_id"] = unit_node_id
        unit["properties"]["nearest_route_node_id"] = route_node_id

    adjacency: dict[str, set[str]] = defaultdict(set)
    for edge in new_edges:
        props = edge["properties"]
        adjacency[props["from"]].add(props["to"])
        if props.get("bidirectional"):
            adjacency[props["to"]].add(props["from"])
    for node in new_nodes:
        node["properties"]["connects_to"] = sorted(adjacency.get(node["properties"]["id"], set()))

    node_ids = {node["properties"]["id"] for node in new_nodes}
    seen: set[str] = set()
    components: list[list[str]] = []
    for node_id in node_ids:
        if node_id in seen:
            continue
        queue = deque([node_id])
        seen.add(node_id)
        component = []
        while queue:
            current = queue.popleft()
            component.append(current)
            for neighbor in adjacency.get(current, set()):
                if neighbor not in seen:
                    seen.add(neighbor)
                    queue.append(neighbor)
        components.append(component)

    nodes_fc["features"] = new_nodes
    edges_fc["features"] = new_edges
    write_fc(NODES_PATH, nodes_fc)
    write_fc(EDGES_PATH, edges_fc)
    write_fc(UNITS_PATH, units_fc)

    return {
        "route_shp": str(route_path),
        "route_shp_features": len(gdf),
        "noded_route_parts": len(route_parts),
        "routing_nodes": len(new_nodes),
        "routing_node_counts": dict(Counter(node["properties"].get("type") for node in new_nodes)),
        "routing_edges": len(new_edges),
        "routing_edge_counts": dict(Counter(edge["properties"].get("type") for edge in new_edges)),
        "connected_units": sum(1 for unit in units if unit["properties"].get("nearest_route_node_id")),
        "components": len(components),
        "largest_component": max((len(component) for component in components), default=0),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("route_shp", nargs="?", default="walkways2.shp")
    parser.add_argument("--stitch-tolerance-m", type=float, default=0.75)
    args = parser.parse_args()

    result = build_graph(ROOT / args.route_shp, args.stitch_tolerance_m)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
