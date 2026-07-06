# PyInstaller spec for Voicely (one-dir build).
# Build with: pyinstaller voicely.spec

from PyInstaller.utils.hooks import collect_all

datas, binaries, hiddenimports = [], [], []
for pkg in ("faster_whisper", "ctranslate2"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

hiddenimports += [
    "global_hotkeys",
    "sounddevice",
    "win32clipboard",
    "win32api",
    "win32crypt",
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
]

a = Analysis(
    ["voicely.py"],
    pathex=[],
    binaries=binaries,
    datas=datas + [("config.json", ".")],
    hiddenimports=hiddenimports,
    excludes=["tkinter", "matplotlib", "IPython", "jupyter"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="voicely",
    debug=False,
    console=True,  # keep the console for status output; --tray hides workflow in the tray
    upx=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    name="voicely",
)
