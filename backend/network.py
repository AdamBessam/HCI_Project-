"""Local network helpers (SPEC §3.1): the URL participants type, and "is this request from this laptop?"."""

import socket

from fastapi import Request

LOCAL_ADDRESSES = {"127.0.0.1", "::1", "::ffff:127.0.0.1", "localhost"}


def lan_ip() -> str:
    """This laptop's address on the local network (e.g. 192.168.1.23), or 127.0.0.1 if it has none."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.connect(("10.255.255.255", 1))  # sends nothing: it only makes the system pick the network card
            return sock.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def participant_url(request: Request, token: str) -> str:
    """http://<LAN IP>:<port>/s/<token>, with the port the experimenter used to open the admin page."""
    port = request.url.port
    return f"http://{lan_ip()}{f':{port}' if port else ''}/s/{token}"


def is_local(request: Request) -> bool:
    return request.client is not None and request.client.host in LOCAL_ADDRESSES
