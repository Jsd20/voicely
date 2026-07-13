# PyInstaller spec for the Voicely backend (one-dir build).
# Packages `python -m app` (console / --sidecar / --mcp) so the Tauri shell
# and Claude Desktop can run it without a Python install.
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
]

a = Analysis(
    ["voicely.py"],
    pathex=[],
    binaries=binaries,
    datas=datas + [("config.example.json", ".")],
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
    console=True,  # stdio is the protocol channel for --sidecar / --mcp
    upx=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    name="voicely",
)
