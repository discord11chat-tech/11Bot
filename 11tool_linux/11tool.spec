"""11tool — Linux PyInstaller spec.

Build a single-folder Linux distribution:

    pyinstaller --noconfirm 11tool.spec

Output lands in dist/11tool/. Run dist/11tool/11tool to launch. For an
AppImage, wrap dist/11tool/ with appimagetool using the same
11tool.desktop and assets/icons/ bundled here.
"""
import os
from PyInstaller.utils.hooks import collect_submodules, collect_data_files


block_cipher = None

hidden = ["krlang", "socks", "sockshandler"]
for mod in ("cryptography", "discord", "aiohttp", "yarl",
            "multidict", "frozenlist", "aiosignal",
            "py7zr", "geoip2", "maxminddb"):
    try:
        hidden += collect_submodules(mod)
    except Exception:
        hidden.append(mod)

for mod in ("PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineCore",
            "PySide6.QtMultimediaWidgets", "PySide6.QtMultimedia"):
    hidden.append(mod)

try:
    hidden += collect_submodules("yt_dlp")
except Exception:
    hidden.append("yt_dlp")

try:
    hidden += collect_submodules("imageio_ffmpeg")
    imageio_data = collect_data_files("imageio_ffmpeg")
except Exception:
    hidden.append("imageio_ffmpeg")
    imageio_data = []

for mod in ("imageio", "PIL"):
    try:
        hidden += collect_submodules(mod)
    except Exception:
        pass

datas = [
    ("discord_ui", "discord_ui"),
    ("assets", "assets"),
    ("11tool.desktop", "."),
    ("11tool_core.py", "."),
    ("linux_tools.py", "."),
    ("linux_distro.py", "."),
]
if os.path.isdir("ipdb"):
    datas.append(("ipdb", "ipdb"))
datas += imageio_data

try:
    datas += collect_data_files("PySide6",
        includes=["Qt/resources/*", "Qt/translations/qtwebengine_locales/*",
                  "Qt/libexec/QtWebEngineProcess*"])
except Exception:
    pass
try:
    datas += collect_data_files("certifi")
except Exception:
    pass


a = Analysis(
    ["11tool_linux.py"],
    pathex=["."],
    binaries=[],
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        "tkinter", "matplotlib", "numpy.distutils", "pytest",
        "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.QtQuick3D",
        "PySide6.QtCharts", "PySide6.QtDataVisualization",
        "PySide6.QtBluetooth", "PySide6.QtNfc", "PySide6.QtPositioning",
    ],
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="11tool",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,          # pure-GUI launch — no leftover terminal
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join("assets", "11tool.png"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="11tool",
)
