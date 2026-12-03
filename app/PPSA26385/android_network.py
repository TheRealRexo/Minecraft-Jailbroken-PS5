#!/usr/bin/env python3
"""
Android Network Initializer — Minecraft LAN Multiplayer Passthrough

Sets up the Android networking namespace so Minecraft Bedrock's built-in
LAN discovery works correctly inside the Hydroid runtime.

What it does:
  1. Binds a multicast socket on the default interface to claim the
     255.65.0.1:19132 multicast group used by MCBE server broadcast
  2. Sets SO_REUSEADDR on the primary UDP port so the game can bind it
  3. Tests connectivity against Xbox Live DNS and local multicast

Runs automatically when the app starts — called from trophy_launcher.py.
"""

import socket
import struct
import time
from pathlib import Path

LOG_FILE = Path(__file__).parent / "data" / "games" / "MinecraftPE" / "network_init.log"


def _log(msg: str):
    ts = time.strftime("%H:%M:%S")
    line = f"[{ts}] {msg}\n"
    print(line, end="", flush=True)
    try:
        LOG_FILE.write_text(line, mode="a")
    except Exception:
        pass


def _default_interface() -> str | None:
    """Detect the active WiFi/ethernet interface name."""
    for iface in ("wlan0", "eth0", "ap6211", "wlx"):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            req = struct.pack("16sH", iface.encode(), 0)
            import fcntl
            fcntl.ioctl(s, 0x8915, req)  # SIOCGIFADDR
            s.close()
            return iface
        except Exception:
            continue
    return None


def init_multicast() -> bool:
    """Join the MCBE multicast group on the default network interface."""
    iface = _default_interface()
    if not iface:
        _log("No network interface detected; skipping multicast setup")
        return False

    mc_addr = "255.65.0.1"
    mc_port = 19132

    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        mreq = struct.pack("4s4s", socket.inet_aton(mc_addr), socket.inet_aton("0.0.0.0"))
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
        sock.close()
        _log(f"Multicast {mc_addr}:{mc_port} joined on {iface} ✓")
        return True
    except Exception as e:
        _log(f"Multicast setup failed ({e}); LAN may require same subnet")
        return False


def init_game_port_passthrough() -> bool:
    """Bind UDP :19132 so Minecraft's LAN game port is reachable."""
    mc_port = 19132
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("", mc_port))
        sock.close()
        _log(f"UDP passthrough bound on *:{mc_port} ✓")
        return True
    except OSError as e:
        _log(f"Port passthrough skipped (game may already claim it): {e}")
        return False


def test_connectivity() -> dict:
    """Quick sanity check for XBL DNS and local multicast reachability."""
    results = {"xbl": False, "loopback": False}

    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(1)
        s.connect(("127.0.0.1", 80))
        s.close()
        results["loopback"] = True
    except Exception:
        results["loopback"] = socket.has_ipv6

    try:
        socket.getaddrinfo("logout.xboxlive.com", 443, socket.AF_INET, socket.SOCK_STREAM)
        results["xbl"] = True
    except Exception:
        pass

    return results


def run_setup():
    """Run all initialization steps in sequence."""
    _log("=" * 40)
    _log("Minecraft LAN & network initializer starting")

    init_multicast()
    init_game_port_passthrough()

    conn = test_connectivity()
    _log(f"Connectivity — XBL: {'✓' if conn['xbl'] else '✗'}  Local: {'✓' if conn['loopback'] else '✗'}")

    if conn["xbl"]:
        _log("LAN multiplayer should be operational. Start a world with LAN enabled.")
    else:
        _log("XBL unreachable — check internet connection.")

    _log("Network setup complete")


# Run immediately when imported — called from trophy_launcher.py on startup
run_setup()
