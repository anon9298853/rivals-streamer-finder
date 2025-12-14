@echo off
REM Marvel Rivals Streamer Finder - Windows Launcher
REM ================================================

REM Set your API credentials here (get free keys from the URLs in README.md)
set MARVEL_RIVALS_API_KEY=YOUR_MARVEL_RIVALS_API_KEY_HERE
set TWITCH_CLIENT_ID=YOUR_TWITCH_CLIENT_ID_HERE
set TWITCH_CLIENT_SECRET=YOUR_TWITCH_CLIENT_SECRET_HERE

REM Default settings - change to your Marvel Rivals username
set USERNAME=YourUsernameHere
set MATCHES=20

REM Install dependencies (only needed first time)
pip install requests >nul 2>&1

REM Run the script
python rivals_scraper.py "%USERNAME%" --matches %MATCHES% -o results.json

echo.
echo Results saved to results.json
pause
