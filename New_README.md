# Grand Quartier Indoor Routing Prototype

This workspace contains a Grand Quartier ground-floor indoor routing prototype.
The current working approach is **manual route lines from QGIS shapefile -> routing GeoJSON -> 2D/2.5D web prototype**.

The user is iterating manually in QGIS by drawing route centerlines as shapefiles (`walkways1.shp`, `walkways2.shp`, `walkways3.shp`). The latest active route source is:

```text
walkways3.shp
```

## Current State

Latest active routing data is in:

```text
data_routing/routing_nodes.geojson
data_routing/routing_edges.geojson
data_processed/units.geojson
```

Current validated counts:

```text
unit_inside_node: 151
walkway_node: 681
routing_edges: 867
walkway edges: 773
unit_entrance edges: 94
units: 151
unnamed units excluded from routing: 51
routable units: 100
graph components including excluded unnamed nodes: 52
routable graph components excluding unnamed nodes: 1
dangling edges: 0
units with exactly one unit node: 151
units connected to nearest route: 100
```

Important modeling decision:

- Each unit currently has exactly **one** point: `unit_inside_node`.
- There are no `unit_front_node` features in the latest workflow.
- Route lines come from the manually drawn shapefile and become `walkway_node` + `walkway` edges.
- Named/searchable unit nodes connect to the nearest projected point on the manual route network using a `unit_entrance` edge.
- Units whose names start with `Unnamed` are excluded from routing and have no route edges connected to their unit nodes.

## Web Prototypes

A local Python server has been used on port `8765`.

Open:

```text
http://localhost:8765/webapp/
http://localhost:8765/webapp/view25d.html
```

The kiosk-style MVP is:

```text
http://localhost:8765/webapp/kiosk.html
```

This kiosk page uses:

```text
Vue 3 from CDN
Three.js polygon/extrusion map
animated route highlight from graph route line_groups
fuzzy place-name matching for unclear speech/search text
```

Example fuzzy search/ask cases:

```text
sefora -> Sephora
sepora -> Sephora
sephra -> Sephora
```

Run it with the FastAPI service so the page can call local tools:

```powershell
cd "D:\OneBuddy\OneBuddy\Routing_Map_Prototype"
python -m uvicorn scripts.grand_quartier_kiosk_api:app --host 127.0.0.1 --port 8765
```

Current kiosk API endpoints:

```text
/api/health
/api/map-data
/api/search
/api/route
/api/ask
```

If no server is running:

```powershell
python -m http.server 8765
```

from this workspace root:

```text
C:\Users\xskyn\Downloads\For grand map
```

Web files:

```text
webapp/index.html      2D route planner
webapp/app.js          2D canvas map, search, Dijkstra routing
webapp/app.css
webapp/view25d.html    Three.js 2.5D polygon viewer
webapp/view25d.js      Extrudes GeoJSON polygons and draws current routes/nodes
webapp/view25d.css
```

The 2.5D page uses Three.js from CDN:

```text
https://unpkg.com/three@0.165.0/
```

## Latest Route Build Workflow

The reusable route importer is:

```text
scripts/build_routes_from_manual_walkways.py
```

Run it with the latest manual route shapefile:

```powershell
python .\scripts\build_routes_from_manual_walkways.py walkways3.shp --stitch-tolerance-m 7.0
```

Then regenerate prototype PNGs:

```powershell
python .\scripts\render_route_node_prototype.py
```

What the importer does:

1. Reads the manual line shapefile.
2. Nodes line intersections and split linework with `shapely.ops.unary_union`.
3. Creates `walkway_node` at line vertices/intersections/projection points.
4. Creates `walkway` edges along each line segment.
5. Keeps or creates one `unit_inside_node` for each unit.
6. Projects every unit point to the nearest manual route line.
7. Adds a `unit_entrance` edge from the unit node to that route projection node.
8. Stitches small gaps between route components using `--stitch-tolerance-m`.
9. After build, detached route-only components were manually removed from the current output.

Notes:

- `--stitch-tolerance-m 7.0` was used for `walkways3.shp` because some route endpoints were visually close but not topologically snapped.
- The importer creates a graph that is suitable for route testing, but the visual quality of `unit_entrance` edges depends on how complete and close the drawn route network is to each unit.

## Manual Route Shapefiles

Relevant shapefiles:

```text
walkways1.shp   early test, only 2 LineStrings
walkways2.shp   larger network, 234 LineStrings
walkways3.shp   latest active network, 234 LineStrings
```

Each shapefile has the usual companion files:

```text
.shp .shx .dbf .prj .cpg .qmd
```

CRS is EPSG:4326 / WGS84.

In QGIS, the user should keep drawing route lines as LineString features and enable snapping so endpoints really connect. Better snapping means fewer artificial stitch edges are needed.

## Processed Data Layers

Processed GeoJSON layers:

```text
data_processed/levels.geojson
data_processed/walkways.geojson
data_processed/units.geojson
data_processed/pois.geojson
data_processed/corridors.geojson
data_processed/vertical_connectors.geojson
```

Routing GeoJSON layers:

```text
data_routing/routing_nodes.geojson
data_routing/routing_edges.geojson
```

Current routing nodes intentionally only include:

```text
unit_inside_node
walkway_node
```

Older workflows generated `corridor_node`, `unit_front_node`, `poi_entrance`, `elevator_node`, and `escalator_node`, but those were removed from the latest manual-route workflow.

## Rendered Prototype Images

Generated by:

```powershell
python .\scripts\render_route_node_prototype.py
```

Outputs:

```text
prototype/ground_floor_routing_nodes_prototype.png
prototype/unit_front_nodes_check.png
prototype/corridor_nodes_check.png
```

In the latest state, `unit_front_node` count is `0`, so the front-node check image is mostly historical.

## Export ZIP

The prototype was exported as:

```text
export_prototype_20260704_191608.zip
Routing_Map_Prototype.zip
```

The ZIP includes:

```text
webapp
data_processed
data_routing
manual_routes/walkways3.*
scripts/build_routes_from_manual_walkways.py
prototype_images
README.txt
```

## Important Backups / Milestones

Useful folders:

```text
backup_before_walkways3_route_prototype_20260704_015742
fixed_geojson_walkways3_route_prototype_20260704_015913
fixed_geojson_walkways2_route_prototype_20260704_014136
fixed_geojson_walkways1_route_prototype_20260703_230354
fixed_geojson_unit_only_nodes_20260703_222126
backup_bad_strict_before_revert_20260703_220504
```

The strict walkway-only route experiment was rejected by the user and reverted. Do not use:

```text
fixed_geojson_strict_walkway_only_routes_20260703_215436
```

unless intentionally inspecting the failed approach.

## Current User Preference

The user prefers:

- Manually drawn route lines in QGIS.
- One node per unit.
- Routes generated from those manual line features.
- Prototype should reflect the latest shapefile route source quickly.

Avoid trying to infer storefront/front direction automatically unless explicitly requested again. The manual route shapefile is the source of truth for walking routes.

## Quick Validation Snippet

Run from workspace root:

```powershell
@'
import json
from collections import Counter, defaultdict, deque

nodes=json.load(open('data_routing/routing_nodes.geojson',encoding='utf-8'))['features']
edges=json.load(open('data_routing/routing_edges.geojson',encoding='utf-8'))['features']
units=json.load(open('data_processed/units.geojson',encoding='utf-8'))['features']

node_by_id={n['properties']['id']:n for n in nodes}
node_ids=set(node_by_id)
adj=defaultdict(set)
for e in edges:
    a=e['properties']['from']; b=e['properties']['to']
    if a in node_ids and b in node_ids:
        adj[a].add(b); adj[b].add(a)

seen=set(); comps=[]
for nid in node_ids:
    if nid in seen: continue
    q=deque([nid]); seen.add(nid); comp=[]
    while q:
        cur=q.popleft(); comp.append(cur)
        for nb in adj[cur]:
            if nb not in seen:
                seen.add(nb); q.append(nb)
    comps.append(comp)

unit_node_counts=Counter(
    n['properties'].get('source_feature_id')
    for n in nodes
    if n['properties'].get('type')=='unit_inside_node'
)
unit_bad=[u['properties']['id'] for u in units if unit_node_counts[u['properties']['id']]!=1]

print('node_counts', dict(Counter(n['properties'].get('type') for n in nodes)))
print('edge_counts', dict(Counter(e['properties'].get('type') for e in edges)))
print('components', len(comps), 'largest', max(map(len, comps)))
print('units_not_exactly_one_node', len(unit_bad), unit_bad[:10])
print('units_with_nearest_route', sum(1 for u in units if u['properties'].get('nearest_route_node_id')))
print('unnamed_units_excluded', sum(1 for u in units if str(u['properties'].get('name','')).lower().startswith('unnamed') and u['properties'].get('routing_excluded')))
print('dangling_edges', sum(1 for e in edges if e['properties']['from'] not in node_ids or e['properties']['to'] not in node_ids))
'@ | python -
```

Expected latest output:

```text
node_counts {'unit_inside_node': 151, 'walkway_node': 681}
edge_counts {'walkway': 773, 'unit_entrance': 94}
components 52 largest 781
units_not_exactly_one_node 0 []
units_with_nearest_route 100
unnamed_units_excluded 51
dangling_edges 0
```
