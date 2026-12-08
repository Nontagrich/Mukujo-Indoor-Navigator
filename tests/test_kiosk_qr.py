"""Tests for the QR mobile hand-off feature. QR generation is pure/local; no network needed."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))

from fastapi.testclient import TestClient

import Routing_Map_Prototype.scripts.grand_quartier_kiosk_api as api
from Routing_Map_Prototype.scripts.kiosk_qr import (
    detect_lan_ip,
    generate_qr_png,
    mobile_route_url,
    public_base_url,
)

client = TestClient(api.app)


def test_detect_lan_ip_returns_ipv4_looking_string():
    ip = detect_lan_ip()
    parts = ip.split(".")
    assert len(parts) == 4
    assert all(part.isdigit() for part in parts)


def test_public_base_url_respects_env_override(monkeypatch):
    public_base_url.cache_clear()
    monkeypatch.setenv("MUKUJO_KIOSK_PUBLIC_BASE_URL", "http://10.0.0.5:9999/")
    assert public_base_url() == "http://10.0.0.5:9999"
    public_base_url.cache_clear()
    monkeypatch.delenv("MUKUJO_KIOSK_PUBLIC_BASE_URL", raising=False)


def test_mobile_route_url_encodes_params(monkeypatch):
    public_base_url.cache_clear()
    monkeypatch.setenv("MUKUJO_KIOSK_PUBLIC_BASE_URL", "http://192.168.1.20:8765")
    url = mobile_route_url("unit_107", "unit_061", "th")
    assert url.startswith("http://192.168.1.20:8765/webapp/mobile-route.html?")
    assert "from=unit_107" in url
    assert "to=unit_061" in url
    assert "lang=th" in url
    public_base_url.cache_clear()
    monkeypatch.delenv("MUKUJO_KIOSK_PUBLIC_BASE_URL", raising=False)


def test_generate_qr_png_returns_valid_png_bytes():
    png_bytes = generate_qr_png("http://example.local/test")
    assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(png_bytes) > 100


def test_qrcode_endpoint_returns_png_image():
    response = client.get("/api/qrcode", params={"from_id": "unit_107", "to_id": "unit_061", "language": "th"})
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_qrcode_endpoint_requires_from_and_to():
    response = client.get("/api/qrcode", params={"from_id": "unit_107"})
    assert response.status_code == 422


def test_health_reports_public_base_url():
    response = client.get("/api/health").json()
    assert response["public_base_url"].startswith("http://")
