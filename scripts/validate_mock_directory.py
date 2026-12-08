#!/usr/bin/env python3
"""Validate Mukujo mock tenant data against the active route graph."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from grand_quartier_kiosk_api import GrandQuartierKioskTools


ROOT = Path(__file__).resolve().parents[1]
UNITS_PATH = ROOT / "data_processed" / "units.geojson"
NODES_PATH = ROOT / "data_routing" / "routing_nodes.geojson"
MOCK_PATH = ROOT / "data_processed" / "mock_venue_directory.json"


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def routable_unit_ids() -> set[str]:
    units = load_json(UNITS_PATH)["features"]
    nodes = load_json(NODES_PATH)["features"]
    node_ids = {node["properties"]["id"] for node in nodes}
    ids = set()
    for feature in units:
        props = feature["properties"]
        node_id = props.get("inside_node_id") or props.get("nearest_route_node_id")
        if not props.get("routing_excluded") and node_id in node_ids:
            ids.add(props["id"])
    return ids


def require(condition: bool, message: str, errors: list[str]) -> None:
    if not condition:
        errors.append(message)


def validate() -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    directory = load_json(MOCK_PATH)
    tenants = directory.get("tenants", [])
    tenant_ids = [tenant.get("unit_id") for tenant in tenants]
    tenant_id_set = set(tenant_ids)
    route_unit_ids = routable_unit_ids()

    require(len(tenants) == 100, f"Expected 100 mock tenants, found {len(tenants)}.", errors)
    require(len(tenant_ids) == len(tenant_id_set), "Duplicate tenant unit_id values found.", errors)
    require(not (tenant_id_set - route_unit_ids), f"Mock tenants include non-routable units: {sorted(tenant_id_set - route_unit_ids)}", errors)
    require(not (route_unit_ids - tenant_id_set), f"Routable units missing mock tenants: {sorted(route_unit_ids - tenant_id_set)}", errors)

    for key in ["display_name", "name_th", "name_en"]:
        counts = Counter(tenant.get(key) for tenant in tenants)
        duplicates = sorted(name for name, count in counts.items() if name and count > 1)
        require(not duplicates, f"Duplicate {key} values: {duplicates}", errors)

    for tenant in tenants:
        unit_id = tenant.get("unit_id")
        for field in [
            "display_name",
            "name_th",
            "name_en",
            "category",
            "subcategory_th",
            "subcategory_en",
            "opening_hours",
            "description_th",
            "description_en",
        ]:
            require(bool(tenant.get(field)), f"{unit_id} missing {field}.", errors)
        require(tenant.get("route_enabled") is True, f"{unit_id} route_enabled must be true.", errors)
        require(bool(tenant.get("aliases_th")), f"{unit_id} missing aliases_th.", errors)
        require(bool(tenant.get("aliases_en")), f"{unit_id} missing aliases_en.", errors)

    if errors:
        return {"status": "failed", "errors": errors, "warnings": warnings}

    tools = GrandQuartierKioskTools()
    default_start = tools.default_start_id
    require(default_start in tools.places_by_id, f"Invalid default_start_id: {default_start}", errors)

    search_failures = []
    route_failures = []
    for tenant in tenants:
        unit_id = tenant["unit_id"]
        for query_field in ["name_th", "name_en"]:
            query = tenant[query_field]
            result = tools.search_poi(query, limit=1)
            top = result["results"][0]["id"] if result["results"] else None
            if top != unit_id:
                search_failures.append({"unit_id": unit_id, "query": query, "top_result": top})
        route = tools.get_route(default_start, unit_id, language="th")
        if route.get("status") != "ok":
            route_failures.append({"unit_id": unit_id, "status": route.get("status")})

    require(not search_failures, f"Search failures: {search_failures[:10]}", errors)
    require(not route_failures, f"Route failures: {route_failures[:10]}", errors)

    sample_queries = {
        "ร้านกาแฟ": "found",
        "ร้านยา": "found",
        "ธนาคาร": "found",
        "มือถือ": "found",
        "เสื้อผ้า": "found",
        "กีฬา": "found",
        "หนังสือ": "found",
        "ซูเปอร์": "found",
    }
    sample_results = {}
    for query, expected_status in sample_queries.items():
        result = tools.search_poi(query, limit=3)
        sample_results[query] = {
            "status": result["status"],
            "top": result["results"][0]["name"] if result["results"] else None,
        }
        if result["status"] != expected_status:
            errors.append(f"Sample query {query!r} returned {result['status']}, expected {expected_status}.")

    route_ask = tools.answer_kiosk_question("พาไปร้านกาแฟ", language="th", current_place_id=default_start)
    require(route_ask.get("route", {}).get("status") == "ok", "Route ask for 'พาไปร้านกาแฟ' did not return ok.", errors)

    gift_ask = tools.answer_kiosk_question("ฉันอยากซื้อของขวัญให้ลูกสาว มีร้านไหนแนะนำไหม", language="th")
    gift_top_places = gift_ask.get("places", [])[:3]
    gift_top_names = [place.get("name") for place in gift_top_places]
    require(gift_ask.get("intent") == "recommendation", "Gift ask did not classify as recommendation.", errors)
    require(
        gift_top_places and all(place.get("category") == "kids" for place in gift_top_places),
        f"Gift ask should recommend kids stores first, got: {gift_top_names}",
        errors,
    )

    restroom_places = [place for place in tools.places if place.get("kind") == "facility" and place.get("category") == "toilets"]
    restroom_search = tools.search_poi("ห้องน้ำ", limit=3)
    restroom_ask = tools.answer_kiosk_question("พาไปห้องน้ำ", language="th", current_place_id=default_start)
    require(restroom_places, "No restroom facilities are available as route targets.", errors)
    require(restroom_search.get("status") == "found", "Restroom search did not return found.", errors)
    require(
        restroom_ask.get("route", {}).get("status") == "ok",
        "Route ask for 'พาไปห้องน้ำ' did not return ok.",
        errors,
    )

    return {
        "status": "ok" if not errors else "failed",
        "errors": errors,
        "warnings": warnings,
        "tenants": len(tenants),
        "routable_units": len(route_unit_ids),
        "default_start_id": default_start,
        "search_checked": len(tenants) * 2,
        "routes_checked": len(tenants),
        "sample_results": sample_results,
        "route_ask_target": route_ask.get("route", {}).get("to", {}).get("name"),
        "gift_ask_top": gift_top_names,
        "restrooms": len(restroom_places),
        "restroom_ask_target": restroom_ask.get("route", {}).get("to", {}).get("name"),
    }


def main() -> None:
    result = validate()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["status"] != "ok":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
