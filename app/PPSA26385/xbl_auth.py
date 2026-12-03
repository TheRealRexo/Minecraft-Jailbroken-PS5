#!/usr/bin/env python3
"""
Xbox Live Authentication Module — v1.2.0
Uses Microsoft OAuth2 Device Code Flow with on-screen QR code for PS5.

Token Exchange Chain:
  MS OAuth access_token → POST user.auth.xboxlive.com → UserToken + UHS
  UserToken + UHS → POST xsts.auth.xboxlive.com → XSTS_Token + XUID

QR Display:
  - Generates a 400×400 PNG QR code of the verification URL
  - Writes auth prompt JSON for the overlay renderer
  - ASCII fallback for CLI use
"""

import json
import time
import urllib.request
import urllib.error
import ssl
import sys
import os
from pathlib import Path

# ── Configuration ──────────────────────────────────────────────────────────────
TITLE_ID = "1739947436"  # Minecraft Bedrock Edition (Android)
SANDBOX = "RETAIL"
CLIENT_ID = "0000000048183522"  # Standard Minecraft Android client ID

AUTH_BASE = "https://login.microsoftonline.com/consumers/oauth2/v2.0"
XBL_AUTH = "https://user.auth.xboxlive.com/user/authenticate"
XSTS_AUTH = "https://xsts.auth.xboxlive.com/xsts/authorize"

DATA_DIR = Path(__file__).parent / "data" / "games" / "MinecraftPE"
TOKEN_FILE = DATA_DIR / "xbl_tokens.json"
QR_FILE    = DATA_DIR / "auth_qr.png"
PROMPT_FILE = DATA_DIR / ".auth_prompt.json"


# ── Helpers ────────────────────────────────────────────────────────────────────
def _ssl_ctx():
    ctx = ssl.create_default_context()
    ca_path = Path(__file__).parent / "assets" / "certs" / "cacert.pem"
    if ca_path.exists():
        ctx.load_verify_locations(str(ca_path))
    return ctx


def _post(url: str, data: dict, headers: dict = None) -> dict:
    body = json.dumps(data).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", "application/json")
    if headers:
        for k, v in headers.items():
            req.add_header(k, v)
    try:
        ctx = _ssl_ctx()
        with urllib.request.urlopen(req, context=ctx, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body_err = e.read().decode("utf-8", errors="replace")
        raise AuthError(f"HTTP {e.code}: {body_err}") from e
    except urllib.error.URLError as e:
        raise AuthError(f"Network error: {e.reason}") from e


class AuthError(Exception):
    pass


# ── QR Code Display ────────────────────────────────────────────────────────────
def _show_qr(auth_info: dict):
    """Generate QR PNG + ASCII fallback + auth prompt file."""
    from .qr_encoder import encode_qr, ascii_qr

    # Prefer verification_uri_complete (has user_code pre-filled), else verification_url
    qr_url = auth_info.get("verification_uri_complete") or auth_info.get("verification_url", "")

    # Generate QR PNG (400×400 with quiet zone)
    QR_FILE.parent.mkdir(parents=True, exist_ok=True)
    try:
        encode_qr(qr_url, str(QR_FILE), size=400, quiet=4)
    except Exception as e:
        print(f"[auth] QR generation warning: {e}", file=sys.stderr)

    # Write auth prompt JSON for overlay renderer
    PROMPT_FILE.write_text(json.dumps({
        "qr_path": str(QR_FILE.relative_to(Path(__file__).parent)),
        "verification_uri": auth_info["verification_url"],
        "verification_uri_complete": qr_url,
        "user_code": auth_info["user_code"],
        "expires_in": auth_info["expires_in"],
        "device_code": auth_info["device_code"],
    }, indent=2))

    # ASCII fallback for terminals
    print()
    print("  ╔══════════════════════════════════════╗")
    print("  ║     SCAN WITH YOUR PHONE CAMERA      ║")
    print("  ╠══════════════════════════════════════╣")
    print(f"  ║  Code : {auth_info['user_code']}                    ║")
    print(f"  ║  URL  : {auth_info['verification_url']}            ║")
    print("  ╚══════════════════════════════════════╝")
    print()
    print(ascii_qr(qr_url, max_width=40))
    print()


def _clear_auth_display():
    """Remove QR and prompt files after successful auth."""
    for f in [QR_FILE, PROMPT_FILE]:
        if f.exists():
            try:
                f.unlink()
            except OSError:
                pass


# ── Device Code Flow ───────────────────────────────────────────────────────────
def get_device_code() -> dict:
    """Step 1: Request device code from Microsoft."""
    resp = _post(f"{AUTH_BASE}/devicecode", {
        "scope": "XboxLive.signin offline_access",
        "client_id": CLIENT_ID,
    })
    return {
        "device_code": resp["device_code"],
        "user_code": resp["user_code"],
        "verification_url": resp["verification_url"],
        "verification_uri_complete": resp.get("verification_uri_complete", ""),
        "expires_in": int(resp["expires_in"]),
        "interval": int(resp.get("interval", 5)),
    }


def poll_token(device_code: str) -> dict:
    """Step 2: Poll for token until user completes auth."""
    resp = _post(f"{AUTH_BASE}/token", {
        "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
        "client_id": CLIENT_ID,
        "device_code": device_code,
    })
    return resp


def initiate_auth() -> dict:
    """
    Kick off the QR-code auth flow.
    Displays QR code + fallback info; returns device_code for polling.
    """
    info = get_device_code()
    _show_qr(info)
    return info


# ── Token Exchange ─────────────────────────────────────────────────────────────
def exchange_ms_token(access_token: str) -> dict:
    """Exchange MS OAuth token for Xbox Live UserToken + UHS."""
    resp = _post(XBL_AUTH, {
        "AuthMethod": "Rps",
        "SiteName": "user.auth.xboxlive.com",
        "RpsToken": f"u={access_token}",
    }, headers={"x-xbl-contract-version": "1"})
    return {
        "user_token": resp["Token"],
        "display_claims": resp.get("DisplayClaims", {}),
    }


def exchange_xbl_token(user_token: str, uhs: str) -> dict:
    """Exchange UserToken + UHS for XSTS token + XUID."""
    resp = _post(XSTS_AUTH, {
        "Properties": {"SandboxId": SANDBOX, "UserTokens": [user_token]},
        "RelyingParty": "http://xboxlive.com",
    }, headers={"x-xbl-contract-version": "1"})
    xbox_user_id = None
    for claim in resp.get("DisplayClaims", {}).get("xui", []):
        if claim.get("uhs") == uhs:
            xbox_user_id = claim.get("xid")
            break
    return {
        "xsts_token": resp["Token"],
        "xuid": xbox_user_id or resp.get("DisplayClaims", {}).get("xui", [{}])[0].get("xid", ""),
        "user_hash": uhs,
    }


# ── Full Auth Flow ─────────────────────────────────────────────────────────────
def authenticate() -> dict:
    """
    Complete auth flow: QR display → poll → exchange → save tokens.
    Returns authenticated credentials dict. Blocks until user scans QR.
    """
    info = initiate_auth()
    device_code = info["device_code"]
    expires_at = time.time() + info["expires_in"]
    interval = info["interval"]

    while time.time() < expires_at:
        try:
            token_resp = poll_token(device_code)
            access_token = token_resp["access_token"]
            refresh_token = token_resp.get("refresh_token", "")
            break
        except AuthError as e:
            err_msg = str(e).lower()
            if "slow" in err_msg or "pending" in err_msg:
                time.sleep(interval)
                continue
            raise

    # Exchange for XBL tokens
    xbl = exchange_ms_token(access_token)
    uhs = xbl["display_claims"].get("u", [{}])[0].get("uhs", "")
    xsts = exchange_xbl_token(xbl["user_token"], uhs)

    # Save tokens securely
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    tokens = {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "user_token": xbl["user_token"],
        "xsts_token": xsts["xsts_token"],
        "xuid": xsts["xuid"],
        "user_hash": uhs,
        "sandbox": SANDBOX,
        "title_id": TITLE_ID,
        "obtained_at": int(time.time()),
    }
    TOKEN_FILE.write_text(json.dumps(tokens, indent=2))
    os.chmod(str(TOKEN_FILE), 0o600)

    # Clean up QR display artifacts
    _clear_auth_display()

    print(f"\n✓ Authenticated as XUID: {xsts['xuid']}")
    return tokens


# ── Token Management ───────────────────────────────────────────────────────────
def load_saved_tokens() -> dict | None:
    if not TOKEN_FILE.exists():
        return None
    try:
        return json.loads(TOKEN_FILE.read_text())
    except (json.JSONDecodeError, PermissionError):
        return None


def ensure_valid_tokens() -> dict:
    saved = load_saved_tokens()
    if saved and time.time() - saved.get("obtained_at", 0) < 3000:
        return saved
    try:
        if saved and saved.get("refresh_token"):
            return refresh_token(saved["refresh_token"])
    except Exception:
        pass
    return authenticate()


def refresh_token(refresh_token: str) -> dict:
    resp = _post(f"{AUTH_BASE}/token", {
        "grant_type": "refresh_token",
        "client_id": CLIENT_ID,
        "refresh_token": refresh_token,
        "scope": "XboxLive.signin offline_access",
    })
    xbl = exchange_ms_token(resp["access_token"])
    uhs = xbl["display_claims"].get("u", [{}])[0].get("uhs", "")
    xsts = exchange_xbl_token(xbl["user_token"], uhs)
    tokens = {
        "access_token": resp["access_token"],
        "refresh_token": resp.get("refresh_token", refresh_token),
        "user_token": xbl["user_token"],
        "xsts_token": xsts["xsts_token"],
        "xuid": xsts["xuid"],
        "user_hash": uhs,
        "sandbox": SANDBOX,
        "title_id": TITLE_ID,
        "obtained_at": int(time.time()),
    }
    TOKEN_FILE.write_text(json.dumps(tokens, indent=2))
    return tokens


def clear_tokens():
    if TOKEN_FILE.exists():
        TOKEN_FILE.unlink()
    _clear_auth_display()
    print("✓ Saved tokens cleared.")


# ── CLI ────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    if "--clear" in sys.argv:
        clear_tokens()
    elif "--test-qr" in sys.argv:
        # Test QR generation without hitting real APIs
        from .qr_encoder import encode_qr, ascii_qr
        test_url = "https://login.microsoftonline.com/consumers/oauth2/v2.0/deviceauth?user_code=TEST12&device_code=XXXX"
        out = "/tmp/mc_auth_test_qr.png"
        encode_qr(test_url, out, size=400)
        print(f"Test QR written to {out}")
        print("\nPreview:")
        print(ascii_qr(test_url))
    else:
        tok = ensure_valid_tokens()
        print(json.dumps(tok, indent=2))
