import socket
import urllib.request

import pytest

from app import netguard
from app.netguard import UrlRejected, is_public_ip, validate_user_url

BAD = [
    "http://localhost/video", "http://127.0.0.1/", "http://127.1/", "http://2130706433/", "http://0x7f000001/",
    "http://[::1]/", "http://[::ffff:127.0.0.1]/", "http://169.254.169.254/latest/meta-data/", "http://10.0.0.5/",
    "http://192.168.1.1/", "http://172.16.0.1/", "http://100.64.0.1/", "http://0.0.0.0/", "http://[fd00:ec2::254]/",
    "http://metadata.google.internal/computeMetadata/v1/", "http://printer.local/", "http://service.internal/x",
    "http://8.8.8.8:22/", "https://www.youtube.com:8443/watch?v=x",
]
INVALID = ["", "   ", "file:///etc/passwd", "ftp://example.com/v.mp4", "javascript:alert(1)", "https://user:pw@youtube.com/watch?v=1",
           "https://exa mple.com/", "https://" + "a" * 3000 + ".com", "notaurl", "gopher://x.com"]


@pytest.mark.parametrize("url", BAD)
def test_blocks_internal_destinations(url):
    with pytest.raises(UrlRejected) as e:
        validate_user_url(url, resolve=False)
    assert e.value.code in ("blocked_destination", "invalid_url")


@pytest.mark.parametrize("url", INVALID)
def test_rejects_invalid(url):
    with pytest.raises(UrlRejected):
        validate_user_url(url, resolve=False)


def test_accepts_and_normalises_public_links():
    assert validate_user_url("youtu.be/abc", resolve=False) == "https://youtu.be/abc"
    assert validate_user_url("Look at this https://www.instagram.com/reel/XYZ/?igsh=1 !!", resolve=False).startswith("https://www.instagram.com/reel/XYZ/")
    assert validate_user_url("HTTPS://WWW.TIKTOK.COM/@a/video/1", resolve=False) == "https://www.tiktok.com/@a/video/1"


def test_public_ip_rules():
    assert is_public_ip("8.8.8.8") and is_public_ip("2606:4700:4700::1111")
    for ip in ("127.0.0.1", "10.1.2.3", "169.254.169.254", "::1", "fe80::1%eth0", "::ffff:10.0.0.1", "224.0.0.1", "100.64.0.1", "fc00::1"):
        assert not is_public_ip(ip), ip


def test_runtime_guard_blocks_connections_to_private_addresses():
    netguard.install_guard()
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", 9), timeout=1)
    with pytest.raises(OSError):
        urllib.request.urlopen("http://169.254.169.254/latest/meta-data/", timeout=1)
    # numeric public addresses still resolve (no network needed for numeric lookups)
    assert socket.getaddrinfo("8.8.8.8", 443)
    # local binds (servers) are unaffected
    assert socket.getaddrinfo(None, 8080, flags=socket.AI_PASSIVE)
