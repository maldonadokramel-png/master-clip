# PyInstaller: empaqueta Master Clip (Windows -> dist\MasterClip\, Mac -> dist/Master Clip.app)
import glob
import os
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

IS_MAC = sys.platform == "darwin"
IS_WIN = os.name == "nt"
HERE = os.path.abspath(SPECPATH)
ROOT = os.path.dirname(HERE)
import shutil
EXE_EXT = ".exe" if IS_WIN else ""
FF = os.environ.get("MC_FFMPEG_DIR") or os.path.dirname(shutil.which("ffmpeg") or "")
if not os.path.isfile(os.path.join(FF, "ffmpeg" + EXE_EXT)):
    raise SystemExit("No encuentro ffmpeg: ponlo en el PATH o define MC_FFMPEG_DIR")

datas = [(os.path.join(ROOT, d), d) for d in ("static", "models", "fonts", "emoji")]
datas.append((os.path.join(ROOT, "LEEME.md"), "."))
datas += collect_data_files("faster_whisper")
datas += collect_data_files("cv2", includes=["data/*.xml"])

binaries = [(os.path.join(FF, "ffmpeg" + EXE_EXT), "ffmpeg"),
            (os.path.join(FF, "ffprobe" + EXE_EXT), "ffmpeg")]
binaries += collect_dynamic_libs("ctranslate2")
# motor JavaScript que YouTube exige a yt-dlp
import deno as _deno
binaries.append((_deno.find_deno_bin(), "deno"))
datas += collect_data_files("yt_dlp_ejs")
if IS_WIN:
    import importlib.util
    spec = importlib.util.find_spec("nvidia")
    for base in (list(spec.submodule_search_locations) if spec else []):
        for sub in ("cublas", "cudnn"):
            for dll in glob.glob(os.path.join(base, sub, "bin", "*.dll")):
                if "nvblas" not in dll:
                    binaries.append((dll, f"nvidia/{sub}/bin"))

hidden = ["engine", "extras", "reacciones", "memes", "resumen", "indicaciones", "estudio",
          "estilos", "titulos", "ia", "montaje", "portadas", "publicar", "transcribir", "yt_dlp_ejs", "deno"]
hidden += (["pystray._darwin", "webview", "webview.platforms.cocoa"] if IS_MAC
           else ["pystray._win32"])

# voz en off (Piper): datos de pronunciacion (espeak-ng) + motor ONNX
from PyInstaller.utils.hooks import collect_all, collect_submodules
datas += collect_data_files("piper_tts")
binaries += collect_dynamic_libs("onnxruntime")
hidden += collect_submodules("piper_tts", filter=lambda n: ".train" not in n
                             and "http_server" not in n)

# Mac M1-M4: Whisper en la GPU de Apple (MLX). Si algo falla, la app usa la CPU.
import platform
if IS_MAC and platform.machine() == "arm64":
    try:
        for pkg in ("mlx", "mlx_whisper"):
            d, b, h = collect_all(pkg)
            datas += d
            binaries += b
            hidden += [x for x in h if "torch" not in x]
        hidden += ["tiktoken", "tiktoken_ext", "tiktoken_ext.openai_public", "numba",
                   "scipy.signal", "more_itertools"]
    except Exception as e:  # noqa: BLE001
        print("AVISO: MLX no se empaqueta:", e)

a = Analysis(
    [os.path.join(ROOT, "app.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    excludes=["nvidia", "tkinter", "matplotlib", "IPython", "pytest", "torch",
              "mlx_whisper.torch_whisper", "mlx_whisper.convert", "piper_tts.train"],
    noarchive=False,
)
pyz = PYZ(a.pure)
icon = os.path.join(HERE, "masterclip.png" if IS_MAC else "masterclip.ico")
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="MasterClip",
    icon=icon,
    console=False,
    upx=False,
    argv_emulation=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="MasterClip")
if IS_MAC:
    app = BUNDLE(
        coll,
        name="Master Clip.app",
        icon=icon,
        bundle_identifier="app.masterclip",
        version="4.0.1",
        info_plist={
            "CFBundleDisplayName": "Master Clip",
            "LSUIElement": True,          # vive en la barra de menus, sin icono en el Dock
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "11.0",
        },
    )
