"""Release build: self-contained programs for the current OS (PyInstaller)
plus the Python packages (wheel + sdist). No Python is needed on the
user's machine to run the programs.

    pip install -r requirements.txt pyinstaller build
    python scripts/build_release.py            # -> release/

Result for the current platform (windows-x64 / macos-arm64 / linux-x64 ...):

    release/OptimaProj-<ver>-<platform>.zip
        OptimaProj.app            (macOS)  or  OptimaProj/OptimaProj.exe + _internal/ (Windows, Linux)
                                  window: character cards + game console (PyQt6)
        optimaproj-cli/           console version (catalog, game, text editor), no Qt inside
        INSTALL.txt
    release/optimaproj-<ver>-py3-none-any.whl, optimaproj-<ver>.tar.gz   (--packages)
    release/SHA256SUMS-<platform>.txt

PyInstaller works in "release" mode by default here: bytecode is
optimised (-O: asserts and __debug__ blocks removed), no debug output,
the window build has no console.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from infra.version import APP_NAME, __version__  # noqa: E402

DATA = [("samples", "samples"), ("config", "config")]


def platform_tag() -> str:
    system = {"darwin": "macos", "win32": "windows"}.get(sys.platform, sys.platform)
    machine = platform.machine().lower()
    arch = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(machine, machine)
    return f"{system}-{arch}"


def pyinstaller(*args: str) -> None:
    command = [sys.executable, "-O", "-m", "PyInstaller", "--noconfirm", "--clean",
               "--distpath", str(ROOT / "build" / "dist"), "--workpath", str(ROOT / "build" / "work"),
               "--specpath", str(ROOT / "build"), *args]
    for source, target in DATA:
        command += ["--add-data", f"{ROOT / source}{os.pathsep}{target}"]
    print("+", " ".join(command[3:]), flush=True)
    subprocess.run(command, check=True, cwd=ROOT)


def build_programs() -> Path:
    dist = ROOT / "build" / "dist"
    shutil.rmtree(dist, ignore_errors=True)
    # window app (GUI by default; all console options still work)
    pyinstaller("--name", APP_NAME, "--windowed", "--onedir",
                "--osx-bundle-identifier", "io.github.mishahmilenko.optimaproj",
                "--exclude-module", "tkinter", "--exclude-module", "pytest",
                str(ROOT / "gui_main.py"))
    # console app without Qt (small)
    pyinstaller("--name", "optimaproj-cli", "--console", "--onedir",
                "--exclude-module", "PyQt6", "--exclude-module", "tkinter", "--exclude-module", "pytest",
                str(ROOT / "main.py"))
    return dist


INSTALL = """OptimaProj {version} ({tag})
Characters catalog (Genshin Impact API) + turn-based text game.

WINDOW VERSION
  Windows : run OptimaProj\\OptimaProj.exe (keep the _internal folder next to it).
            SmartScreen may warn about an unknown publisher: "More info" -> "Run anyway".
  macOS   : drag OptimaProj.app to Applications and open it. The app is not signed:
            the first time right-click -> Open -> Open (or run
            xattr -dr com.apple.quarantine OptimaProj.app).
  Linux   : ./OptimaProj/OptimaProj  (needs a desktop session; libxkbcommon, libEGL)

  The public API is sometimes down; the app then offers offline mode with bundled
  samples. Start with --offline to use them right away.

CONSOLE VERSION
  optimaproj-cli/optimaproj-cli --chars --offline      (Windows: optimaproj-cli.exe)
  optimaproj-cli/optimaproj-cli --help

YOUR DATA (saves, autosave, portrait cache) is stored in the system folders:
  Windows %LOCALAPPDATA%\\OptimaProj, macOS ~/Library/Application Support/OptimaProj
  and ~/Library/Caches/OptimaProj, Linux ~/.local/share/optimaproj and ~/.cache/optimaproj.
  Updating or deleting the program does not touch them. --home DIR keeps everything in DIR.

Source, design document and issues: https://github.com/MishaHmilenko/optimaProj
"""


def package(dist: Path, out: Path, tag: str) -> Path:
    archive = out / f"{APP_NAME}-{__version__}-{tag}.zip"
    items = [p for p in (dist / f"{APP_NAME}.app", dist / APP_NAME, dist / "optimaproj-cli") if p.exists()]
    if sys.platform == "darwin":  # the .app already contains everything; skip the onedir twin
        items = [p for p in items if p.name != APP_NAME]
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for item in items:
            for path in sorted(item.rglob("*")):
                rel = path.relative_to(dist)
                if path.is_symlink():  # keep framework symlinks inside the .app
                    info = zipfile.ZipInfo(str(rel))
                    info.external_attr = (0o120777 << 16)
                    zf.writestr(info, os.readlink(path))
                elif path.is_file():
                    zf.write(path, rel)
        zf.writestr("INSTALL.txt", INSTALL.format(version=__version__, tag=tag))
    return archive


def build_packages(out: Path) -> list[Path]:
    subprocess.run([sys.executable, "-m", "build", "--outdir", str(out), str(ROOT)], check=True)
    shutil.rmtree(ROOT / "build" / "lib", ignore_errors=True)
    for egg in ROOT.glob("*.egg-info"):
        shutil.rmtree(egg)
    return sorted(out.glob("optimaproj-*"))


def checksums(files: list[Path], out: Path, tag: str) -> Path:
    lines = [f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}" for f in files]
    target = out / f"SHA256SUMS-{tag}.txt"
    target.write_text("\n".join(lines) + "\n")
    return target


def smoke_test(dist: Path) -> None:
    """The built console program must start without Python installed."""
    exe = dist / "optimaproj-cli" / ("optimaproj-cli.exe" if sys.platform == "win32" else "optimaproj-cli")
    home = ROOT / "build" / "smoke-home"
    result = subprocess.run([str(exe), "--chars", "--offline", "--home", str(home), "db", "chars"],
                            capture_output=True, text=True, timeout=120)
    print(result.stdout[-300:], result.stderr[-300:])
    if result.returncode != 0 or "albedo" not in result.stdout:
        raise SystemExit("smoke test of the console build failed")


def gui_self_test(dist: Path, out: Path, tag: str) -> Path:
    """The built window app must start, load the catalog (offline samples)
    and draw the cards; it saves a screenshot of itself and quits."""
    if sys.platform == "darwin":
        exe = dist / f"{APP_NAME}.app" / "Contents" / "MacOS" / APP_NAME
    else:
        exe = dist / APP_NAME / (f"{APP_NAME}.exe" if sys.platform == "win32" else APP_NAME)
    shot = out / f"screenshot-{tag}.png"
    env = dict(os.environ, QT_QPA_PLATFORM=os.environ.get("QT_QPA_PLATFORM", "offscreen"))
    if sys.platform == "win32" and "QT_QPA_FONTDIR" not in env:
        # the headless "offscreen" platform does not see the Windows font folder
        # (a real window does); without it the screenshot shows boxes instead of text
        env["QT_QPA_FONTDIR"] = str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts")
    result = subprocess.run([str(exe), "--offline", "--home", str(ROOT / "build" / "smoke-gui"),
                             "--self-test", str(shot)], env=env, capture_output=True, text=True, timeout=180)
    print(result.stdout[-300:], result.stderr[-500:])
    if result.returncode != 0 or not shot.is_file():
        raise SystemExit(f"GUI self-test of the window build failed (exit {result.returncode})")
    return shot


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--packages", action="store_true", help="also build wheel + sdist")
    parser.add_argument("--out", default=str(ROOT / "release"))
    options = parser.parse_args()
    out = Path(options.out)
    out.mkdir(parents=True, exist_ok=True)
    tag = platform_tag()
    dist = build_programs()
    smoke_test(dist)
    gui_self_test(dist, out, tag)
    files = [package(dist, out, tag)]
    if options.packages:
        files += build_packages(out)
    print("built:", *(f"{f.name} ({f.stat().st_size / 1_048_576:.1f} MB)" for f in files), sep="\n  ")
    checksums(files, out, tag)


if __name__ == "__main__":
    main()
