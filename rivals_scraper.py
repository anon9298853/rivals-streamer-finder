#!/usr/bin/env python3
"""
Marvel Rivals Streamer Finder

Fetches match history from MarvelRivalsAPI and cross-references player names
with Twitch to identify streamers in your games.

Works on Windows, macOS, and Linux.
"""

import os
import re
import json
import logging
import argparse
from datetime import datetime
from difflib import SequenceMatcher
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import quote

import requests

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@dataclass
class TwitchUser:
    """Represents a Twitch user."""
    id: str
    login: str
    display_name: str
    broadcaster_type: str
    description: str
    profile_image_url: str
    is_live: bool = False
    stream_title: Optional[str] = None
    game_name: Optional[str] = None
    viewer_count: int = 0
    # Track which matches this player was seen in: list of "MM/DD/YY - MapName"
    match_info: list[str] = field(default_factory=list)
    original_name: Optional[str] = None  # Original in-game name if fuzzy matched


@dataclass
class MatchPlayer:
    """Represents a player from a match."""
    name: str
    player_uid: Optional[str] = None
    hero: Optional[str] = None
    kills: int = 0
    deaths: int = 0
    assists: int = 0
    team: Optional[str] = None


@dataclass
class Match:
    """Represents a match."""
    match_id: str
    result: str  # 'WIN', 'LOSS', 'DRAW'
    map_name: str
    mode: str
    date: str
    formatted_date: str = ""
    duration: Optional[str] = None
    players: list[MatchPlayer] = field(default_factory=list)


class TwitchAPI:
    """Handles Twitch Helix API interactions."""

    BASE_URL = "https://api.twitch.tv/helix"

    def __init__(self, client_id: str, client_secret: str):
        self.client_id = client_id
        self.client_secret = client_secret
        self.access_token: Optional[str] = None
        self._get_app_access_token()

    def _get_app_access_token(self) -> None:
        """Get OAuth2 app access token."""
        url = "https://id.twitch.tv/oauth2/token"
        params = {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "grant_type": "client_credentials"
        }

        try:
            response = requests.post(url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()
            self.access_token = data["access_token"]
            logger.info("Successfully obtained Twitch access token")
        except requests.RequestException as e:
            logger.error(f"Failed to get Twitch access token: {e}")
            raise

    def _make_request(self, endpoint: str, params: dict = None) -> dict:
        """Make authenticated request to Twitch API."""
        headers = {
            "Client-ID": self.client_id,
            "Authorization": f"Bearer {self.access_token}"
        }

        url = f"{self.BASE_URL}/{endpoint}"
        response = requests.get(url, headers=headers, params=params, timeout=10)
        response.raise_for_status()
        return response.json()

    def get_users(self, logins: list[str]) -> list[TwitchUser]:
        """Get user info for multiple usernames (up to 100 per request)."""
        users = []

        for i in range(0, len(logins), 100):
            batch = logins[i:i+100]
            params = [("login", login) for login in batch]

            try:
                data = self._make_request("users", params)
                for user_data in data.get("data", []):
                    users.append(TwitchUser(
                        id=user_data["id"],
                        login=user_data["login"],
                        display_name=user_data["display_name"],
                        broadcaster_type=user_data.get("broadcaster_type", ""),
                        description=user_data.get("description", ""),
                        profile_image_url=user_data.get("profile_image_url", "")
                    ))
            except requests.RequestException as e:
                logger.warning(f"Error fetching users batch: {e}")

        return users

    def get_streams(self, user_ids: list[str]) -> dict[str, dict]:
        """Check if users are currently streaming."""
        streams = {}

        for i in range(0, len(user_ids), 100):
            batch = user_ids[i:i+100]
            params = [("user_id", uid) for uid in batch]

            try:
                data = self._make_request("streams", params)
                for stream in data.get("data", []):
                    streams[stream["user_id"]] = {
                        "title": stream.get("title", ""),
                        "game_name": stream.get("game_name", ""),
                        "viewer_count": stream.get("viewer_count", 0),
                        "started_at": stream.get("started_at", "")
                    }
            except requests.RequestException as e:
                logger.warning(f"Error fetching streams batch: {e}")

        return streams

    def find_streamers(self, player_data: dict[str, list[str]], fuzzy: bool = False) -> list[TwitchUser]:
        """
        Find which usernames exist on Twitch and check if they're streaming.

        Args:
            player_data: Dict mapping player names to list of match info strings they appeared in
            fuzzy: If True, also try fuzzy matching for similar usernames
        """
        # Normalize usernames and track original names
        cleaned = {}  # normalized -> (original_name, match_info_list)
        for name, info_list in player_data.items():
            clean = self._normalize_username(name)
            if clean:
                cleaned[clean] = (name, info_list)

        if not cleaned:
            return []

        # Get exact matches first
        twitch_users = self.get_users(list(cleaned.keys()))
        found_logins = {u.login.lower() for u in twitch_users}

        # Attach match info and original names to found users
        for user in twitch_users:
            login_lower = user.login.lower()
            if login_lower in cleaned:
                orig_name, info_list = cleaned[login_lower]
                user.match_info = info_list
                if orig_name.lower() != user.login.lower():
                    user.original_name = orig_name

        # Fuzzy matching for usernames that didn't match exactly
        if fuzzy:
            unmatched = {k: v for k, v in cleaned.items() if k not in found_logins}
            if unmatched:
                fuzzy_matches = self._fuzzy_search(unmatched, found_logins)
                for user in fuzzy_matches:
                    twitch_users.append(user)

        if not twitch_users:
            return []

        # Check which are live
        user_ids = [u.id for u in twitch_users]
        live_streams = self.get_streams(user_ids)

        for user in twitch_users:
            if user.id in live_streams:
                stream = live_streams[user.id]
                user.is_live = True
                user.stream_title = stream["title"]
                user.game_name = stream["game_name"]
                user.viewer_count = stream["viewer_count"]

        return twitch_users

    def _fuzzy_search(self, unmatched: dict, already_found: set) -> list[TwitchUser]:
        """Try fuzzy matching for unmatched usernames."""
        fuzzy_results = []

        # Generate variations of unmatched names
        variations = {}
        for clean_name, (orig_name, info_list) in unmatched.items():
            # Try common variations
            candidates = self._generate_variations(clean_name)
            for candidate in candidates:
                if candidate not in already_found and candidate not in variations:
                    variations[candidate] = (orig_name, info_list)

        if not variations:
            return []

        # Check variations on Twitch
        logger.info(f"Trying {len(variations)} fuzzy name variations...")
        found_users = self.get_users(list(variations.keys()))

        for user in found_users:
            login_lower = user.login.lower()
            if login_lower in variations:
                orig_name, info_list = variations[login_lower]
                user.match_info = info_list
                user.original_name = orig_name
                fuzzy_results.append(user)
                already_found.add(login_lower)

        return fuzzy_results

    def _generate_variations(self, name: str) -> list[str]:
        """Generate common username variations."""
        variations = []

        # Add/remove common prefixes/suffixes
        prefixes = ['ttv', 'twitch', 'live', 'the', 'its', 'im', 'just']
        suffixes = ['ttv', 'tv', 'live', 'yt', 'gaming', 'plays', 'official']

        # Remove prefix if present
        for prefix in prefixes:
            if name.startswith(prefix) and len(name) > len(prefix) + 3:
                variations.append(name[len(prefix):])

        # Remove suffix if present
        for suffix in suffixes:
            if name.endswith(suffix) and len(name) > len(suffix) + 3:
                variations.append(name[:-len(suffix)])

        # Add prefixes
        for prefix in ['ttv', 'the']:
            candidate = prefix + name
            if 4 <= len(candidate) <= 25:
                variations.append(candidate)

        # Remove underscores/numbers
        no_underscore = name.replace('_', '')
        if no_underscore != name and len(no_underscore) >= 4:
            variations.append(no_underscore)

        no_numbers = re.sub(r'\d+$', '', name)
        if no_numbers != name and len(no_numbers) >= 4:
            variations.append(no_numbers)

        return list(set(variations))

    @staticmethod
    def _normalize_username(name: str) -> Optional[str]:
        """Normalize a game username to potential Twitch username."""
        # Remove common tags like [TAG], (TAG), {TAG}
        name = re.sub(r'[\[\(\{].*?[\]\)\}]', '', name)
        # Remove spaces and special chars, keep alphanumeric + underscore
        clean = re.sub(r'[^a-zA-Z0-9_]', '', name)
        # Twitch requires 4-25 characters
        if 4 <= len(clean) <= 25:
            return clean.lower()
        return None


class MarvelRivalsAPI:
    """Handles MarvelRivalsAPI.com interactions."""

    BASE_URL_V1 = "https://marvelrivalsapi.com/api/v1"
    BASE_URL_V2 = "https://marvelrivalsapi.com/api/v2"

    def __init__(self, api_key: str):
        self.api_key = api_key
        self.session = requests.Session()
        self.session.headers.update({
            "x-api-key": api_key,
            "Accept": "application/json"
        })

    def _make_request(self, endpoint: str, version: int = 1, params: dict = None) -> dict:
        """Make authenticated request to Marvel Rivals API."""
        base_url = self.BASE_URL_V2 if version == 2 else self.BASE_URL_V1
        url = f"{base_url}/{endpoint}"
        response = self.session.get(url, params=params, timeout=30)
        response.raise_for_status()
        return response.json()

    def get_player_uid(self, username: str) -> Optional[str]:
        """Get player UID from username."""
        try:
            encoded = quote(username, safe='')
            data = self._make_request(f"player/{encoded}", version=1)
            uid = data.get("uid")
            if uid:
                logger.info(f"Found player UID: {uid} for username: {username}")
                return str(uid)
            return None
        except requests.RequestException as e:
            logger.error(f"Failed to get player UID: {e}")
            return None

    def get_player_match_history(self, player_uid: str, limit: int = 20) -> list[dict]:
        """Get match history for a player using v2 API."""
        try:
            # v2 endpoint has match history data
            data = self._make_request(f"player/{player_uid}/match-history", version=2)
            matches = data.get("match_history", [])
            logger.info(f"Retrieved {len(matches)} matches from API")
            return matches[:limit]
        except requests.RequestException as e:
            logger.error(f"Failed to get match history: {e}")
            return []

    def get_match_details(self, match_uid: str) -> Optional[dict]:
        """Get detailed info for a specific match including all players."""
        try:
            data = self._make_request(f"match/{match_uid}", version=1)
            # Data is nested under match_details
            return data.get("match_details", data)
        except requests.RequestException as e:
            logger.warning(f"Failed to get match details for {match_uid}: {e}")
            return None

    def update_player(self, player_uid: str) -> bool:
        """Trigger a refresh of player data (takes 0-30 min)."""
        try:
            data = self._make_request(f"player/{player_uid}/update", version=1)
            if data.get("success"):
                logger.info(f"Update triggered: {data.get('message')}")
                return True
            return False
        except requests.RequestException as e:
            logger.error(f"Failed to trigger update: {e}")
            return False


class StreamerFinder:
    """Main application class combining API calls."""

    def __init__(self, twitch_client_id: str, twitch_client_secret: str, rivals_api_key: str):
        self.twitch = TwitchAPI(twitch_client_id, twitch_client_secret)
        self.rivals = MarvelRivalsAPI(rivals_api_key)

    def find_streamers_in_matches(self, username: str, max_matches: int = 20, fuzzy: bool = False) -> dict:
        """Main workflow: fetch matches and find streamers."""
        logger.info(f"Starting analysis for player: {username}")

        # Step 1: Get player UID from username
        logger.info("Looking up player UID...")
        player_uid = self.rivals.get_player_uid(username)

        if not player_uid:
            logger.error(f"Could not find player: {username}")
            return self._empty_results(username)

        # Step 2: Get match history using UID
        logger.info("Fetching match history from MarvelRivalsAPI...")
        match_history = self.rivals.get_player_match_history(player_uid, max_matches)

        if not match_history:
            logger.warning("No matches found")
            return self._empty_results(username)

        # Step 3: Get player names from each match
        logger.info(f"Fetching details for {len(match_history)} matches...")
        player_matches = {}  # player_name -> list of match dates
        matches = []

        for i, match_data in enumerate(match_history):
            match_uid = match_data.get("match_uid")
            if not match_uid:
                continue

            logger.info(f"Processing match {i+1}/{len(match_history)}: {match_uid}")

            # Get full match details
            match_details = self.rivals.get_match_details(match_uid)
            if not match_details:
                continue

            # Parse timestamp
            timestamp = match_data.get("match_time_stamp", 0)
            try:
                dt = datetime.fromtimestamp(timestamp)
                formatted_date = dt.strftime("%Y-%m-%d %H:%M")
                date_short = dt.strftime("%m/%d/%y")
            except:
                formatted_date = str(timestamp)
                date_short = "?"

            # Get map name from match details
            map_id = match_data.get("match_map_id", "Unknown")
            # Map IDs to readable names (fetched from MarvelRivalsAPI)
            map_names = {
                1032: "Yggdrasill Path",
                1034: "Shin-Shibuya",
                1101: "Hall of Djalia",
                1118: "Sanctum Sanctorum",
                1148: "Spider-Islands",
                1154: "Odin's Archive",
                1155: "Bifrost Garden",
                1156: "Throne Room",
                1161: "Stellar Spaceport",
                1162: "Imperial Institute of Science",
                1201: "Midtown",
                1217: "Central Park",
                1230: "Shin-Shibuya",
                1231: "Yggdrasill Path",
                1235: "Birnin T'Challa",
                1236: "Royal Palace",
                1240: "Symbiotic Surface",
                1243: "Frozen Airfield",
                1244: "Super-Soldier Factory",
                1245: "Spider-Islands",
                1246: "Ninomaru",
                1254: "Royal Palace",
                1267: "Hall of Djalia",
                1272: "Birnin T'Challa",
                1273: "Grove",
                1281: "Carousel",
                1286: "Arakko",
                1287: "Hell's Heaven",
                1288: "Hell's Heaven",
                1289: "Dancing Stage",
                1290: "Symbiotic Surface",
                1291: "Midtown",
                1292: "Central Park",
                1294: "Celestial Codex",
                1295: "Celestial Vault",
                1296: "Celestial Hand",
                1302: "Birnin T'Challa",
                1307: "Throne of Knull",
                1309: "Krakoa",
                1310: "Krakoa",
                1311: "Arakko",
                1312: "Ninomaru",
                1313: "Ninomaru",
                1314: "Digital Duel Grounds",
                1317: "Celestial Husk",
                1318: "Celestial Husk",
                1320: "Throne of Knull",
                1321: "Odin's Archive",
                1322: "Ninomaru",
                1371: "Carousel",
                1373: "Bifrost Garden",
                1374: "Throne Room",
                1375: "The Grove",
                1376: "Stellar Spaceport",
                1377: "Imperial Institute of Science",
                1378: "Celestial Codex",
                1379: "Celestial Vault",
                1380: "Celestial Hand",
                1381: "Warrior Falls",
                1382: "Cradle",
                1383: "Eldritch Monument",
                1384: "Frozen Airfield",
                1385: "Super-Soldier Factory",
                1388: "Shin-Shibuya",
                1389: "Spider-Islands",
                1391: "Birnin T'Challa",
                1392: "Hell's Heaven",
                1393: "Symbiotic Surface",
                1394: "Midtown",
                1395: "Central Park",
                1396: "Krakoa",
                1397: "Arakko",
                1398: "Celestial Husk",
                2041: "Heart of Heaven",
                2042: "Heart of Heaven",
            }
            map_name = map_names.get(map_id, f"Map {map_id}")

            # Create match info string: "MM/DD/YY - MapName"
            match_info_str = f'{date_short} - "{map_name}"'

            # Extract player names
            match_players_data = match_details.get("match_players", [])
            players = []

            for player_data in match_players_data:
                nick_name = player_data.get("nick_name", "")
                if nick_name:
                    # Track which matches this player was in
                    if nick_name not in player_matches:
                        player_matches[nick_name] = []
                    player_matches[nick_name].append(match_info_str)

                    players.append(MatchPlayer(
                        name=nick_name,
                        player_uid=player_data.get("player_uid"),
                        kills=player_data.get("kills", 0),
                        deaths=player_data.get("deaths", 0),
                        assists=player_data.get("assists", 0),
                        team=player_data.get("camp")
                    ))

            # Build match object
            game_mode = match_details.get("game_mode", {})
            match = Match(
                match_id=match_uid,
                result="WIN" if match_data.get("match_player", {}).get("is_win") else "LOSS",
                map_name=str(match_data.get("match_map_id", "Unknown")),
                mode=game_mode.get("game_mode_name", "Unknown"),
                date=str(timestamp),
                formatted_date=formatted_date,
                duration=str(match_data.get("match_play_duration", "")),
                players=players
            )
            matches.append(match)

        # Remove the target user from player list
        player_matches.pop(username, None)
        logger.info(f"Found {len(player_matches)} unique players across {len(matches)} matches")

        # Step 4: Check which are Twitch streamers
        logger.info("Checking Twitch for streamer accounts...")
        if fuzzy:
            logger.info("Fuzzy matching enabled - will try name variations")
        streamers = self.twitch.find_streamers(player_matches, fuzzy=fuzzy)

        live_streamers = [s for s in streamers if s.is_live]
        offline_streamers = [s for s in streamers if not s.is_live]

        logger.info(f"Found {len(streamers)} Twitch accounts ({len(live_streamers)} currently live)")

        return {
            "target_user": username,
            "matches_analyzed": len(matches),
            "unique_players": len(player_matches),
            "fuzzy_enabled": fuzzy,
            "matches": [self._match_to_dict(m) for m in matches],
            "streamers": {
                "total": len(streamers),
                "live": [self._streamer_to_dict(s) for s in live_streamers],
                "offline": [self._streamer_to_dict(s) for s in offline_streamers]
            }
        }

    def _empty_results(self, username: str) -> dict:
        return {
            "target_user": username,
            "matches_analyzed": 0,
            "unique_players": 0,
            "fuzzy_enabled": False,
            "matches": [],
            "streamers": {"total": 0, "live": [], "offline": []}
        }

    @staticmethod
    def _match_to_dict(match: Match) -> dict:
        return {
            "id": match.match_id,
            "result": match.result,
            "map": match.map_name,
            "mode": match.mode,
            "date": match.formatted_date,
            "duration": match.duration,
            "players": [p.name for p in match.players]
        }

    @staticmethod
    def _streamer_to_dict(streamer: TwitchUser) -> dict:
        return {
            "twitch_username": streamer.login,
            "display_name": streamer.display_name,
            "url": f"https://twitch.tv/{streamer.login}",
            "is_live": streamer.is_live,
            "broadcaster_type": streamer.broadcaster_type,
            "stream_title": streamer.stream_title,
            "game": streamer.game_name,
            "viewers": streamer.viewer_count,
            "match_info": streamer.match_info,
            "original_name": streamer.original_name
        }


def print_results(results: dict) -> None:
    """Pretty print the results."""
    print("\n" + "="*60)
    print("MARVEL RIVALS STREAMER FINDER")
    print("="*60)
    print(f"\nPlayer: {results['target_user']}")
    print(f"Matches Analyzed: {results['matches_analyzed']}")
    print(f"Unique Players Found: {results['unique_players']}")
    if results.get('fuzzy_enabled'):
        print("Fuzzy Matching: Enabled")

    streamers = results['streamers']
    print(f"\nTWITCH ACCOUNTS FOUND: {streamers['total']}")

    if streamers['live']:
        print(f"\n[LIVE] CURRENTLY STREAMING ({len(streamers['live'])}):")
        print("-"*40)
        for s in streamers['live']:
            _print_streamer(s)

    if streamers['offline']:
        print(f"\n[OFFLINE] STREAMERS ({len(streamers['offline'])}):")
        print("-"*40)
        for s in streamers['offline']:
            _print_streamer(s, compact=True)

    print("\n" + "="*60)


def _print_streamer(s: dict, compact: bool = False) -> None:
    """Print a single streamer entry."""
    fuzzy_note = f" (in-game: {s['original_name']})" if s['original_name'] else ""
    btype = f" [{s['broadcaster_type']}]" if s['broadcaster_type'] else ""

    # Format match info - show each match on URL line
    match_info = s.get('match_info', [])

    if compact:
        print(f"  * {s['display_name']}{btype}{fuzzy_note}")
        if match_info:
            for info in match_info:
                print(f"    {s['url']} ({info})")
        else:
            print(f"    {s['url']}")
    else:
        print(f"  * {s['display_name']}{fuzzy_note}")
        print(f"    URL: {s['url']}")
        print(f"    Playing: {s['game']}")
        print(f"    Viewers: {s['viewers']}")
        if match_info:
            print(f"    Matches:")
            for info in match_info:
                print(f"      - {info}")
        title = s['stream_title'] or ""
        print(f"    Title: {title[:50]}..." if len(title) > 50 else f"    Title: {title}")
        print()


def main():
    parser = argparse.ArgumentParser(
        description="Find Twitch streamers in your Marvel Rivals match history",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python rivals_scraper.py "MyUsername"
  python rivals_scraper.py "MyUsername" --matches 10
  python rivals_scraper.py "MyUsername" --fuzzy
  python rivals_scraper.py --update

Environment Variables:
  MARVEL_RIVALS_API_KEY   - Get free key at https://marvelrivalsapi.com/
  TWITCH_CLIENT_ID        - Get at https://dev.twitch.tv/console/apps
  TWITCH_CLIENT_SECRET    - Get at https://dev.twitch.tv/console/apps
"""
    )
    parser.add_argument(
        "username",
        help="Your Marvel Rivals username"
    )
    parser.add_argument(
        "--matches", "-m",
        type=int,
        default=20,
        help="Maximum matches to analyze (default: 20)"
    )
    parser.add_argument(
        "--fuzzy", "-f",
        action="store_true",
        help="Enable fuzzy matching for similar usernames (finds more streamers)"
    )
    parser.add_argument(
        "--output", "-o",
        help="Output JSON file path"
    )
    parser.add_argument(
        "--rivals-api-key",
        default=os.environ.get("MARVEL_RIVALS_API_KEY"),
        help="MarvelRivalsAPI key (or set MARVEL_RIVALS_API_KEY env var)"
    )
    parser.add_argument(
        "--twitch-client-id",
        default=os.environ.get("TWITCH_CLIENT_ID"),
        help="Twitch Client ID (or set TWITCH_CLIENT_ID env var)"
    )
    parser.add_argument(
        "--twitch-client-secret",
        default=os.environ.get("TWITCH_CLIENT_SECRET"),
        help="Twitch Client Secret (or set TWITCH_CLIENT_SECRET env var)"
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose logging"
    )
    parser.add_argument(
        "--update", "-u",
        action="store_true",
        help="Trigger API to refresh player match history (takes 0-30 min)"
    )

    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    # Validate credentials
    if not args.rivals_api_key:
        print("ERROR: MarvelRivalsAPI key required.")
        print("\nGet a free API key at: https://marvelrivalsapi.com/")
        print("\nSet environment variable:")
        print("  Windows:  set MARVEL_RIVALS_API_KEY=your_api_key")
        print("  Mac/Linux: export MARVEL_RIVALS_API_KEY='your_api_key'")
        return 1

    # Twitch credentials only required when not just updating
    if not args.update and (not args.twitch_client_id or not args.twitch_client_secret):
        print("ERROR: Twitch API credentials required.")
        print("\nSet environment variables:")
        print("  Windows:")
        print("    set TWITCH_CLIENT_ID=your_client_id")
        print("    set TWITCH_CLIENT_SECRET=your_client_secret")
        print("  Mac/Linux:")
        print("    export TWITCH_CLIENT_ID='your_client_id'")
        print("    export TWITCH_CLIENT_SECRET='your_client_secret'")
        print("\nGet credentials at: https://dev.twitch.tv/console/apps")
        return 1

    try:
        print("\nMarvel Rivals Streamer Finder")
        print("=" * 40)

        # Handle --update flag
        if args.update:
            print(f"Triggering data refresh for: {args.username}")
            api = MarvelRivalsAPI(args.rivals_api_key)
            uid = api.get_player_uid(args.username)
            if uid:
                if api.update_player(uid):
                    print("\nUpdate triggered! Your match history will refresh within 0-30 minutes.")
                    print("Run the script again later without --update to see results.")
                else:
                    print("\nFailed to trigger update. You may need to wait 30 min between updates.")
            else:
                print(f"\nCould not find player: {args.username}")
            return 0

        print(f"Analyzing matches for: {args.username}")
        print(f"Max matches: {args.matches}")
        if args.fuzzy:
            print("Fuzzy matching: Enabled")
        print()

        finder = StreamerFinder(
            args.twitch_client_id,
            args.twitch_client_secret,
            args.rivals_api_key
        )
        results = finder.find_streamers_in_matches(
            username=args.username,
            max_matches=args.matches,
            fuzzy=args.fuzzy
        )

        print_results(results)

        if args.output:
            with open(args.output, 'w') as f:
                json.dump(results, f, indent=2)
            print(f"\nResults saved to: {args.output}")

        return 0

    except KeyboardInterrupt:
        print("\n\nCancelled by user.")
        return 1
    except Exception as e:
        logger.error(f"Error: {e}")
        return 1


if __name__ == "__main__":
    exit(main())
