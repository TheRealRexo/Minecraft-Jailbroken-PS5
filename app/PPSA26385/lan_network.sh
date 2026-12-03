#!/bin/sh
# lan_network.sh — Hydroid LAN multiplayer networking setup for Minecraft Bedrock
#
# Minecraft Bedrock LAN mode relies on:
#   1. UDP multicast (255.65.0.1:19132) for server list discovery
#   2. mDNS/Bonjour (port 5353) for local name resolution
#   3. Standard UDP port 19132 for game traffic
#
# Run this script ONCE after the PS5 homebrew app is installed.
# Requires root / psdevlogin access via SSH or shadowmountplus payload.
#
# Usage:
#   chmod +x lan_network.sh
#   ./lan_network.sh    # apply rules
#   ./lan_network.sh --unapply  # remove rules (clean uninstall)

set -e

IPTABLES="iptables"

# ── Colours ────────────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
info()  { printf "${GREEN}[LAN]${NC} %s\n" "$*"; }
warn()  { printf "${YELLOW}[LAN]${NC} %s\n" "$*"; }
err()   { printf "${RED}[LAN]${NC} %s\n" "$*" >&2; }

# ── Helpers ────────────────────────────────────────────────────────────────────
has_ipt()  { command -v $IPTABLES >/dev/null 2>&1; }
chain_exists() { $IPTABLES -L "$1" -n >/dev/null 2>&1; }

# ── Apply rules ────────────────────────────────────────────────────────────────
apply_rules() {
    if ! has_ipt; then
        err "iptables not found. Ensure you're running as root."
        exit 1
    fi

    info "Creating HYDROID_LAN chain..."
    $IPTABLES -N HYDROID_LAN 2>/dev/null || true

    # --- Layer 1: Allow UDP multicast for MCBE server discovery (255.65.0.1) ---
    info "Rule 1/4: Allowing UDP multicast 255.65.0.1:19132 ..."
    $IPTABLES -A HYDROID_LAN -p udp -d 255.65.0.1/32 --dport 19132 -j ACCEPT

    # --- Layer 2: Allow standard MCBE game port ---
    info "Rule 2/4: Allowing UDP port 19132 ..."
    $IPTABLES -A HYDROID_LAN -p udp --dport 19132 -j ACCEPT

    # --- Layer 3: Allow mDNS/Bonjour for service discovery (port 5353) ---
    info "Rule 3/4: Allowing mDNS (UDP 5353) ..."
    $IPTABLES -A HYDROID_LAN -p udp --dport 5353 -j ACCEPT

    # --- Layer 4: Jump from INPUT to our chain for hydroid apps ---
    if ! chain_exists HYDROID_LAN_JUMP; then
        $IPTABLES -N HYDROID_LAN_JUMP
    fi
    # Insert at top so it's checked early
    $IPTABLES -I INPUT 1 -j HYDROID_LAN_JUMP
    $IPTABLES -A HYDROID_LAN_JUMP -j HYDROID_LAN
    # Fall-through to default policy
    $IPTABLES -A HYDROID_LAN_JUMP -j RETURN

    info "Done! LAN multiplayer should now work in Minecraft Bedrock."
    info ""
    info "In-game: World → Play → Create New World → Multiplayer → Set to 'Visible to LAN Players'"
    warn "Other devices on the same WiFi must also be connected to your network."
}

# ── Remove rules ───────────────────────────────────────────────────────────────
unapply_rules() {
    if ! has_ipt; then
        err "iptables not found."
        exit 1
    fi
    info "Removing HYDROID_LAN firewall rules..."
    $IPTABLES -D INPUT -j HYDROID_LAN_JUMP 2>/dev/null || true
    $IPTABLES -F HYDROID_LAN_JUMP 2>/dev/null || true
    $IPTABLES -X HYDROID_LAN_JUMP 2>/dev/null || true
    $IPTABLES -F HYDROID_LAN 2>/dev/null || true
    $IPTABLES -X HYDROID_LAN 2>/dev/null || true
    info "Firewall rules removed."
}

# ── Check status ───────────────────────────────────────────────────────────────
status() {
    echo "═══ LAN Network Status ═══"
    if ! has_ipt; then
        err "iptables not available"
        exit 1
    fi
    if chain_exists HYDROID_LAN; then
        echo "[OK] HYDROID_LAN chain exists"
        $IPTABLES -L HYDROID_LAN -n -v
        echo ""
        echo "Rules applied:"
        $IPTABLES -S HYDROID_LAN 2>/dev/null || true
    else
        warn "HYDROID_LAN chain not found — rules are not active"
    fi
    echo ""
    echo "Test: run 'mcsetup test-lan' from Minecraft app directory to verify."
}

# ── Main ───────────────────────────────────────────────────────────────────────
case "${1:-}" in
    --unapply|remove|uninstall)
        unapply_rules
        ;;
    --status|check)
        status
        ;;
    --help|-h)
        echo "Usage: $0 [OPTIONS]"
        echo ""
        echo "Options:"
        echo "  (none)       Apply LAN firewall rules (default)"
        echo "  --unapply    Remove all LAN firewall rules"
        echo "  --status     Show current rule state"
        echo "  --help       Show this help"
        ;;
    "")
        apply_rules
        ;;
    *)
        err "Unknown option: $1"
        exit 1
        ;;
esac
