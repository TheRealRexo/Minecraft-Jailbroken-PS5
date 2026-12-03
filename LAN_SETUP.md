# Minecraft LAN Multiplayer Setup Guide
#
# This document describes how to enable LAN multiplayer for Minecraft Bedrock
# when running via Hydroid on a jailbroken PS5.
#
# ── What is needed ─────────────────────────────────────────────────────────────
#
# LAN multiplayer in Minecraft Bedrock requires two things:
#   1. The Hydroid network stack allows UDP multicast (server broadcast discovery)
#   2. The PS5 and other devices share the same local WiFi network
#
# The lan_network.sh script handles the iptables rules automatically.
#
# ── One-time setup ─────────────────────────────────────────────────────────────
#
# After copying the package to /data/homebrew/ on the PS5:
#
#   ssh root@<ps5-ip>
#   cd /data/homebrew/PPSA26385
#   chmod +x lan_network.sh
#   ./lan_network.sh
#
# Verify rules are active:
#   ./lan_network.sh --status
#
# ── In-game steps ──────────────────────────────────────────────────────────────
#
# HOST (PS5):
#   1. Launch Minecraft from the PS5 home screen
#   2. Sign in with your Microsoft account (if not already)
#   3. Go to PLAY → CREATE NEW WORLD
#   4. Under MULTIPLAYER, set 「Visible to LAN Players」 = ON
#   5. Start the world — you'll see "Lan World" in the corner
#
# GUEST (phone / tablet / another console):
#   1. Connect to the SAME WiFi network as the PS5
#   2. Launch Minecraft Bedrock on that device
#   3. Go to PLAY → the PS5 world should appear under「Friends」tab →「Available Games」
#   4. Join the game
#
# ── Troubleshooting ────────────────────────────────────────────────────────────
#
# "World doesn't show up on other devices"
#   → Run: ./lan_network.sh --status
#   → If missing, re-run: ./lan_network.sh
#   → Ensure both devices are on the SAME subnet (not guest network / AP isolation)
#
# "Connection timeout"
#   → On the PS5, check that UPnP is enabled in router settings
#   → Try setting a static IP for the PS5 so the LAN host address is stable
#   → Other devices may need to use the PS5's IP directly (Settings → Controller → ... )
#
# Rules blocking traffic
#   → Check: iptables -L HYDROID_LAN -n -v
#   → To reset: ./lan_network.sh --unapply && ./lan_network.sh
#
# ── Removing rules ─────────────────────────────────────────────────────────────
#
#   ./lan_network.sh --unapply
#
# ── Firewall rules reference ──────────────────────────────────────────────────
#
# Rule                           Port  Proto  Purpose
# ---------------------------------------------------------------
# ACCEPT udp 255.65.0.1:19132    19132  UDP   MCBE multicast discovery
# ACCEPT udp * :19132            19132  UDP   MCBE game traffic
# ACCEPT udp * :5353              5353  UDP   mDNS/Bonjour service discovery
