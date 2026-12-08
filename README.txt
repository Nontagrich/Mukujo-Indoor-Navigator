Grand Quartier routing prototype export

Open locally through a web server, for example from the original workspace:
http://localhost:8765/webapp/
http://localhost:8765/webapp/view25d.html

Included:
- webapp: 2D route prototype and 2.5D Three.js view
- data_processed: processed GeoJSON layers
- data_routing: current routing_nodes/routing_edges
- manual_routes: walkways3 shapefile route source
- scripts: manual walkway route importer
- prototype_images: rendered PNG checks

Kiosk MVP:
- Run API + kiosk: python -m uvicorn scripts.grand_quartier_kiosk_api:app --host 127.0.0.1 --port 8765
- Open: http://127.0.0.1:8765/webapp/kiosk.html
- API endpoints: /api/health, /api/search, /api/route, /api/ask, /api/map-data
- UI stack: Vue 3 from CDN + Three.js polygon map with animated route effect
- Search supports fuzzy place-name matching for unclear speech, e.g. sefora/sepora -> Sephora

Exported: 20260704_191608
