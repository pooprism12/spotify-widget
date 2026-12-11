# Togepi – Spotify Now Playing Widget

A small frameless, always-on-top macOS widget that shows the current Spotify track
and lets you play/pause, skip, seek, shuffle and repeat. It talks to the Spotify
desktop app through AppleScript, so **no Spotify API key or login is needed**.

## Requirements

| Requirement | Why |
|---|---|
| macOS | Uses AppleScript (`osascript`) and WebKit via pywebview |
| Spotify **desktop app** | The widget controls it via AppleScript |
| Python 3.13 | Version the app was built with (3.10+ should also work) |
| `pywebview` | Window + web UI (pulls in PyObjC and its Cocoa/WebKit bindings automatically) |
| `pyinstaller` | Only needed to build `togepi.app` |

## Install with Homebrew

```bash
# 1. Homebrew itself (skip if you have it)
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# 2. Python
brew install python@3.13

# 3. Spotify desktop app
brew install --cask spotify
```

Nothing else comes from brew – everything else is a Python package (below).

## Set up the Python environment

```bash
cd ~/Downloads/spoti
python3.13 -m venv .venv
source .venv/bin/activate
pip install pywebview pyinstaller
```

## Run from source

```bash
source .venv/bin/activate
python widget.py
```

Open Spotify and play something first. The widget appears in the bottom-right corner.

`index.html`, `style.css`, `mew.gif` and `spotiposter.png` must stay in the same folder as `widget.py`.

## Build the .app

```bash
cd ~/Downloads/spoti
source .venv/bin/activate
pip install pywebview pyinstaller   # first time only
pyinstaller --noconfirm togepi.spec # --noconfirm overwrites an old build
open dist/togepi.app
```

- The result is `dist/togepi.app`; drag it into `/Applications` if you like.
- The spec uses `togepi.icns` as the icon, so keep that file in the folder. The HTML/CSS and images (`index.html`, `style.css`, `mew.gif`, `spotiposter.png`) are bundled automatically.
- After any code change, run `pyinstaller --noconfirm togepi.spec` again.
- If the icon doesn't update, macOS has cached it: run `touch dist/togepi.app` or `killall Dock`.
- Each rebuild is a new binary, so macOS may ask for the Spotify Automation permission again (see below).

## Permissions (important)

The first time the widget runs, macOS asks whether it may control Spotify. Click **OK**.
If you missed it or clicked "Don't Allow":

**System Settings → Privacy & Security → Automation →** enable **Spotify** under the
app that is running the widget (Terminal / your IDE / togepi).

Without this, the widget shows nothing and the buttons do nothing.

## Project files

| File | Purpose |
|---|---|
| `widget.py` | Python backend (window + AppleScript calls) |
| `index.html`, `style.css` | Widget UI |
| `mew.gif`, `spotiposter.png` | Images shown in the widget |
| `togepi.spec` | PyInstaller build recipe |
| `togepi.icns` | App icon |

## Troubleshooting

- **Blank / "nothing playing":** Spotify must be running and a track loaded; check the Automation permission above.
- **App crashed when pressing ×:** fixed in `widget.py` (`quit()` now closes from a timer thread and exits with `os._exit(0)`). Rebuild the app with `pyinstaller --noconfirm togepi.spec` to get the fix.
- **`Can't find index.html`:** run `python widget.py` from the project folder with all files present.
- **`ModuleNotFoundError: webview`:** activate the venv and run `pip install pywebview`.
