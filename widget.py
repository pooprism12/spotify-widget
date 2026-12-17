import json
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
MINI_HEIGHT = 80     # height of the compact "mini bar" mode

# Window position / mode are remembered between launches
STATE_DIR = os.path.expanduser('~/Library/Application Support/Togepi')
STATE_FILE = os.path.join(STATE_DIR, 'state.json')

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


def load_state() -> Dict:
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(**changes):
    state = load_state()
    state.update(changes)
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        with open(STATE_FILE, 'w') as f:
            json.dump(state, f)
    except Exception as e:
        print(f"Could not save state: {e}")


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
        # Volume changes arrive many times a second while dragging the slider.
        # Spotify answers AppleScript one request at a time, so we only ever
        # keep the LATEST wanted value and apply it from a single worker.
        self._vol_lock = threading.Lock()
        self._vol_target = None
        self._vol_busy = False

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
            'mini': bool(load_state().get('mini', False)),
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
                        set vol to sound volume

                        return trackName & d & trackArtist & d & trackAlbum & d & isPlaying & d & trackPosition & d & trackDuration & d & trackArt & d & isShuffling & d & isRepeating & d & vol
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
            if len(parts) == 10:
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
                    'volume': int(float(parts[9].replace(',', '.'))),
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

    def set_volume(self, percent: float):
        """Spotify volume, 0-100 (calls are coalesced: latest value wins)"""
        with self._vol_lock:
            self._vol_target = max(0, min(100, int(percent)))
            if self._vol_busy:
                return
            self._vol_busy = True
        threading.Thread(target=self._volume_worker, daemon=True).start()

    def _volume_worker(self):
        while True:
            with self._vol_lock:
                value = self._vol_target
                self._vol_target = None
                if value is None:
                    self._vol_busy = False
                    return
            spotify_command(f'set sound volume to {value}')

    def activate_spotify(self):
        """Bring the Spotify app to the front"""
        run_applescript('tell application "Spotify" to activate')

    def copy_link(self) -> bool:
        """Copy the share link of the current track to the clipboard"""
        uri = run_applescript(
            'if application "Spotify" is running then '
            'tell application "Spotify" to return spotify url of current track'
        )
        # spotify:track:ID -> https://open.spotify.com/track/ID
        parts = uri.split(':')
        if len(parts) != 3 or parts[0] != 'spotify' or parts[1] == 'local':
            return False
        link = f'https://open.spotify.com/{parts[1]}/{parts[2]}'
        try:
            subprocess.run(['pbcopy'], input=link, text=True, timeout=5)
            return True
        except Exception as e:
            print(f"Copy error: {e}")
            return False

    def set_mini(self, mini: bool):
        """Switch between the full poster and the compact bar"""
        save_state(mini=bool(mini))
        if self._window:
            self._window.resize(WIDTH, MINI_HEIGHT if mini else HEIGHT)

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
    state = load_state()
    start_height = MINI_HEIGHT if state.get('mini') else HEIGHT

    # Last saved position if it is still on screen, otherwise the
    # bottom-right corner of the main screen (centred if that can't be worked out)
    x = None
    y = None
    try:
        screen = webview.screens[0]
        x = screen.width - WIDTH - 40
        y = screen.height - HEIGHT - 100
        sx, sy = state.get('x'), state.get('y')
        if isinstance(sx, int) and isinstance(sy, int) \
                and 0 <= sx <= screen.width - 100 and 0 <= sy <= screen.height - 60:
            x, y = sx, sy
    except Exception as e:
        print(f"Screen size error: {e}")

    api._window = webview.create_window(
        'Now Playing',
        url=os.path.join(BASE_DIR, 'index.html'),
        js_api=api,
        width=WIDTH,
        height=start_height,
        x=x,
        y=y,
        frameless=True,      # no title bar
        easy_drag=False,     # only the .pywebview-drag-region element drags
        on_top=True,
        resizable=False,
        transparent=True,    # lets the rounded corners show the desktop behind
    )

    def on_moved(new_x, new_y):
        save_state(x=int(new_x), y=int(new_y))

    api._window.events.moved += on_moved
    webview.start()