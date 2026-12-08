#!/usr/bin/env python3
"""QR code generation for the Mukujo kiosk's mobile hand-off feature.

Lets a visitor scan a QR code on the kiosk screen and continue viewing turn-by-turn
directions on their own phone. This only works if the phone is on the same local
network as the kiosk (see MUKUJO_KIOSK_PUBLIC_BASE_URL below) -- there is no public
internet exposure here, by design.
"""

from __future__ import annotations

import io
import os
import socket
from functools import lru_cache

DEFAULT_PORT = 8765


def detect_lan_ip() -> str:
    """Best-effort guess at this machine's LAN-facing IP address.

    Opens a UDP socket toward a public IP without sending any packets -- this just
    forces the OS to pick a real outbound interface/IP, so it works even offline.
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


@lru_cache(maxsize=1)
def public_base_url() -> str:
    """Base URL other devices on the same network should use to reach this kiosk."""
    override = os.environ.get("MUKUJO_KIOSK_PUBLIC_BASE_URL")
    if override:
        return override.rstrip("/")
    return f"http://{detect_lan_ip()}:{DEFAULT_PORT}"


def mobile_route_url(from_id: str, to_id: str, language: str = "th") -> str:
    from urllib.parse import urlencode

    query = urlencode({"from": from_id, "to": to_id, "lang": language})
    return f"{public_base_url()}/webapp/mobile-route.html?{query}"


def generate_qr_png(data: str, *, box_size: int = 8, border: int = 2) -> bytes:
    import qrcode

    img = qrcode.make(data, box_size=box_size, border=border)
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()
