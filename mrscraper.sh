#!/bin/bash
# Marvel Rivals Streamer Finder - Mac/Linux Launcher
# ===================================================

# Set your API credentials here (get free keys from the URLs in README.md)
export MARVEL_RIVALS_API_KEY="YOUR_MARVEL_RIVALS_API_KEY_HERE"
export TWITCH_CLIENT_ID="YOUR_TWITCH_CLIENT_ID_HERE"
export TWITCH_CLIENT_SECRET="YOUR_TWITCH_CLIENT_SECRET_HERE"

# Default settings - change to your Marvel Rivals username
USERNAME="YourUsernameHere"
MATCHES=20

# Install dependencies (only needed first time)
pip3 install requests -q 2>/dev/null

# Run the script
python3 rivals_scraper.py "$USERNAME" --matches $MATCHES -o results.json

echo ""
echo "Results saved to results.json"
