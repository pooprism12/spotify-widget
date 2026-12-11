import os
import subprocess
import sys
import threading
from typing import Optional, Dict

import webview  # pip install pywebview


# ---------------------------------------------------------------------------
# SETTINGS
# ---------------------------------------------------------------------------
POSTER_FILES = ['spotiposter.png', 'spotiposter.jpg']  
GIF_FILES = ['mew.gif']       # gif shown in the yellow box at the top

# Must match the .card size in style.css
WIDTH = 420
HEIGHT = 590

# Folder holding index.html, style.css, the poster and the gif.
# Inside a packaged .app, PyInstaller unpacks them to sys._MEIPASS instead.
BASE_DIR = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))


def run_applescript(script: str) -> str:
    """Execute AppleScript and return the result"""
    try:
        result = subprocess.run(
            ['osascript', '-e', script],
            capture_output=True,
            text=True,
            timeout=5
        )
        return result.stdout.strip()
    except Exception as e:
        print(f"AppleScript error: {e}")
        return ""


def spotify_command(command: str):
    """Send a one-line command to Spotify (does nothing if Spotify is closed)"""
    run_applescript(f'if application "Spotify" is running then tell application "Spotify" to {command}')


def existing_file(name: str) -> Optional[str]:
    """Return name if that file sits next to this script, otherwise None"""
    if os.path.exists(os.path.join(BASE_DIR, name)):
        return name
    return None


class Api:
    """Everything the web page is allowed to call.

    In JavaScript these show up as pywebview.api.<method>(). pywebview runs
    each call on its own thread, so slow AppleScript never freezes the page.
    Attributes starting with "_" are hidden from the page.
    """

    def __init__(self):
        self._window = None

    def get_config(self) -> Dict:
        """One-off settings the page needs when it loads"""
        poster = None
        for name in POSTER_FILES:
            poster = existing_file(name)
            if poster:
                break

        gif = None
        for name in GIF_FILES:
            gif = existing_file(name)
            if gif:
                break

        return {
            'poster': poster,
            'gif': gif,
        }

    def get_track(self) -> Optional[Dict]:
        """Get currently playing track from Spotify (None if nothing is playing)"""
        # character id 31 is an invisible separator, so a "|" in a song
        # title can't break the parsing
        script = '''
        set d to character id 31
        if application "Spotify" is running then
            tell application "Spotify"
                try
                    if player state is playing or player state is paused then
                        set trackName to name of current track
                        set trackArtist to artist of current track
                        set trackAlbum to album of current track
                        set isPlaying to (player state is playing)
                        set trackPosition to player position
                        set trackDuration to duration of current track
                        set trackArt to artwork url of current track
                        set isShuffling to shuffling
                        set isRepeating to repeating

                        return trackName & d & trackArtist & d & trackAlbum & d & isPlaying & d & trackPosition & d & trackDuration & d & trackArt & d & isShuffling & d & isRepeating
                    end if
                end try
            end tell
        end if
        return ""
        '''

        result = run_applescript(script)

        if not result:
            return None

        try:
            parts = result.split("\x1f")
            if len(parts) == 9:
                progress = parts[4].replace(',', '.')
                duration = parts[5].replace(',', '.')

                return {
                    'title': parts[0],
                    'artist': parts[1],
                    'album': parts[2],
                    'is_playing': parts[3] == 'true',
                    # Spotify: position is in seconds, duration is already in ms
                    'progress_ms': int(float(progress) * 1000),
                    'duration_ms': int(float(duration)),
                    'cover_url': parts[6],
                    'shuffling': parts[7] == 'true',
                    'repeating': parts[8] == 'true',
                }
        except Exception as e:
            print(f"Parse error: {e}")

        return None

    def toggle_play(self):
        spotify_command('playpause')

    def next_track(self):
        spotify_command('next track')

    def previous_track(self):
        spotify_command('previous track')

    def toggle_shuffle(self):
        spotify_command('set shuffling to not shuffling')

    def toggle_repeat(self):
        spotify_command('set repeating to not repeating')

    def seek(self, seconds: float):
        """Jump to a position in the current track"""
        spotify_command(f'set player position to {float(seconds):.2f}')

    def quit(self):
        # Close from a separate timer thread, then hard-exit so Cocoa
        # can't crash while tearing down the window off the main thread
        def _close():
            try:
                if self._window:
                    self._window.destroy()
            finally:
                os._exit(0)
        threading.Timer(0.1, _close).start()


if __name__ == "__main__":
    # The page files must sit in the same folder as this script
    for name in ['index.html', 'style.css']:
        if not existing_file(name):
            print(f"Can't find {name} in {BASE_DIR}")
            print(f"Files in that folder: {sorted(os.listdir(BASE_DIR))}")
            raise SystemExit(1)

    api = Api()

    # Bottom-right corner of the main screen (centred if that can't be worked out)
    x = None
    y = None
    try:
        screen = webview.screens[0]
        x = screen.width - WIDTH - 40
        y = screen.height - HEIGHT - 100
    except Exception as e:
        print(f"Screen size error: {e}")

    api._window = webview.create_window(
        'Now Playing',
        url=os.path.join(BASE_DIR, 'index.html'),
        js_api=api,
        width=WIDTH,
        height=HEIGHT,
        x=x,
        y=y,
        frameless=True,      # no title bar
        easy_drag=False,     # only the .pywebview-drag-region element drags
        on_top=True,
        resizable=False,
        transparent=True,    # lets the rounded corners show the desktop behind
    )
    webview.start()