# PyInstaller build recipe for the togepi widget.
# Build with:   pyinstaller "togepi.spec"
# Result:       dist/togepi.app

import os

# Files the app needs at runtime. Optional ones are only added if they exist.
datas = [('index.html', '.'), ('style.css', '.')]
for name in ['spotiposter.png', 'spotiposter.jpg', 'mew.gif']:
    if os.path.exists(name):
        datas.append((name, '.'))

a = Analysis(
    ['widget.py'],
    datas=datas,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='togepi',
    console=False,          # no Terminal window
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    name='togepi',
)

app = BUNDLE(
    coll,
    name='togepi.app',
    icon='togepi.icns',            
    bundle_identifier='com.yanyan.nowplaying',
    info_plist={
        # Without this line macOS silently blocks the app from talking to Spotify
        'NSAppleEventsUsageDescription': 'Togepi reads the current song from Spotify and controls playback.',
    },
)
