# Marvel Rivals Streamer Finder

Find Twitch streamers in your Marvel Rivals match history. This tool fetches your recent matches from the MarvelRivalsAPI and cross-references player names with Twitch to identify streamers you've played with or against.

## Features

- Fetches match history from [MarvelRivalsAPI](https://marvelrivalsapi.com/)
- Cross-references players with Twitch API
- Shows which streamers are currently live
- Displays match date and specific map name for each encounter
- Fuzzy matching to find streamers with similar usernames (ttv prefixes, etc.)
- Works on Windows, macOS, and Linux
- No browser/Selenium required - pure API calls

## Requirements

- Python 3.8+
- Free API key from [MarvelRivalsAPI](https://marvelrivalsapi.com/)
- Twitch Developer credentials from [Twitch Developer Console](https://dev.twitch.tv/console/apps)

## Installation

1. Clone this repository:
   ```bash
   git clone https://github.com/YOUR_USERNAME/rivals-streamer-finder.git
   cd rivals-streamer-finder
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Set up your API credentials (see Configuration below)

## Configuration

### Option 1: Environment Variables

```bash
# Mac/Linux
export MARVEL_RIVALS_API_KEY="your_api_key_here"
export TWITCH_CLIENT_ID="your_client_id_here"
export TWITCH_CLIENT_SECRET="your_client_secret_here"

# Windows
set MARVEL_RIVALS_API_KEY=your_api_key_here
set TWITCH_CLIENT_ID=your_client_id_here
set TWITCH_CLIENT_SECRET=your_client_secret_here
```

### Option 2: Edit Launcher Scripts

Edit `mrscraper.sh` (Mac/Linux) or `run.bat` (Windows) and fill in your credentials.

## Usage

### Basic Usage

```bash
python3 rivals_scraper.py "YourUsername"
```

### With Options

```bash
# Analyze last 10 matches
python3 rivals_scraper.py "YourUsername" --matches 10

# Enable fuzzy matching (finds more streamers with ttv prefixes, etc.)
python3 rivals_scraper.py "YourUsername" --fuzzy

# Save results to JSON
python3 rivals_scraper.py "YourUsername" -o results.json

# Trigger data refresh (if match history is stale)
python3 rivals_scraper.py "YourUsername" --update
```

### Using Launcher Scripts

**Mac/Linux:**
```bash
chmod +x mrscraper.sh
./mrscraper.sh
```

**Windows:**
```cmd
run.bat
```

## Command Line Options

| Option | Description |
|--------|-------------|
| `username` | Your Marvel Rivals username |
| `--matches`, `-m` | Maximum matches to analyze (default: 20) |
| `--fuzzy`, `-f` | Enable fuzzy matching for similar usernames |
| `--output`, `-o` | Output JSON file path |
| `--update`, `-u` | Trigger API to refresh player data (takes 0-30 min) |
| `--verbose`, `-v` | Enable verbose logging |

## Example Output

```
============================================================
MARVEL RIVALS STREAMER FINDER
============================================================

Player: YourUsername
Matches Analyzed: 5
Unique Players Found: 53

TWITCH ACCOUNTS FOUND: 38

[LIVE] CURRENTLY STREAMING (1):
----------------------------------------
  * dinn88
    URL: https://twitch.tv/dinn88
    Playing: Marvel Rivals
    Viewers: 3
    Matches:
      - 12/14/25 - "Celestial Husk"
    Title: need 1 viewer to survive no power


[OFFLINE] STREAMERS (37):
----------------------------------------
  * kancled (in-game: kancled.)
    https://twitch.tv/kancled (12/14/25 - "Symbiotic Surface")
  * nongyy
    https://twitch.tv/nongyy (12/14/25 - "Midtown")
  * prodth
    https://twitch.tv/prodth (12/14/25 - "Midtown")
  * deltaloosh (in-game: Delta Loosh)
    https://twitch.tv/deltaloosh (12/14/25 - "Hell's Heaven")
  * MAXfps_
    https://twitch.tv/maxfps_ (12/14/25 - "Celestial Husk")
  * iblamedylan
    https://twitch.tv/iblamedylan (12/14/25 - "Heart of Heaven")
  ...

============================================================
```

## Getting API Keys

### MarvelRivalsAPI Key (Free)
1. Go to [marvelrivalsapi.com](https://marvelrivalsapi.com/)
2. Sign up for a free account (10,000 requests/day)
3. Copy your API key from the dashboard

### Twitch API Credentials (Free)
1. Go to [Twitch Developer Console](https://dev.twitch.tv/console/apps)
2. Log in with your Twitch account
3. Click "Register Your Application"
4. Fill in:
   - Name: "Marvel Rivals Streamer Finder" (or any name)
   - OAuth Redirect URLs: `http://localhost`
   - Category: "Application Integration"
5. Click "Create"
6. Copy the Client ID and generate a Client Secret

## How It Works

1. **Player Lookup**: Finds your player UID from the MarvelRivalsAPI
2. **Match History**: Fetches your recent competitive matches
3. **Player Extraction**: Gets all player names from each match
4. **Name Normalization**: Cleans usernames (removes clan tags, special chars)
5. **Twitch Lookup**: Batch queries Twitch Helix API to find matching accounts
6. **Fuzzy Matching**: Optionally tries name variations (ttv prefix/suffix, etc.)
7. **Live Check**: Queries active streams to identify who's currently broadcasting

## Troubleshooting

### "No matches found"
- Your match history may need to be indexed. Run with `--update` flag first
- Wait 10-30 minutes for the API to refresh your data

### "Could not find player"
- Check your username spelling (case-sensitive)
- Verify you have recent match activity

### "Failed to get Twitch access token"
- Verify your Twitch Client ID and Secret are correct
- Check they haven't been revoked in the developer console

## License

MIT License - feel free to use and modify as needed.

## Acknowledgments

- [MarvelRivalsAPI](https://marvelrivalsapi.com/) for match data
- [Twitch API](https://dev.twitch.tv/) for streamer information
