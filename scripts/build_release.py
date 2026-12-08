"""Build Windows release artifacts (`dist/BuckshotRouletteAI-<ver>-windows-x64.exe` & source zip)."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import zipfile

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST_DIR = os.path.join(ROOT_DIR, "dist")
BUILD_DIR = os.path.join(ROOT_DIR, "build")

INCLUDE_FILES = (
    "main.py",
    "README.md",
    "README.zh-CN.md",
    "LICENSE",
    "CHANGELOG.md",
    "pyproject.toml",
)

INCLUDE_DIRS = (
    "bridge",
    "engine",
    "ui",
    "docs",
)

PYINSTALLER_EXCLUDES = (
    "numpy",
    "PIL",
    "matplotlib",
    "scipy",
    "pandas",
    "pytest",
    "unittest",
    "pydoc",
    "test",
    "xmlrpc",
    "sqlite3",
    "lib2to3",
)


def build_zip(version: str) -> str:
    os.makedirs(DIST_DIR, exist_ok=True)
    clean_ver = version.strip()
    archive_name = f"buckshot-roulette-ai-{clean_ver}-windows.zip"
    out_path = os.path.join(DIST_DIR, archive_name)
    prefix = f"buckshot-roulette-ai-{clean_ver}"

    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in INCLUDE_FILES:
            full = os.path.join(ROOT_DIR, rel)
            if os.path.isfile(full):
                zf.write(full, os.path.join(prefix, rel))

        for dname in INCLUDE_DIRS:
            dfull = os.path.join(ROOT_DIR, dname)
            if not os.path.isdir(dfull):
                continue
            for r, _dirs, files in os.walk(dfull):
                if "__pycache__" in r:
                    continue
                for fname in sorted(files):
                    if fname.endswith((".pyc", ".pyo")):
                        continue
                    fp = os.path.join(r, fname)
                    rel_path = os.path.relpath(fp, ROOT_DIR)
                    zf.write(fp, os.path.join(prefix, rel_path))

    return out_path


def build_exe(version: str, run_selftest: bool = True) -> str:
    """Build a standalone zero-Python single-file Windows executable via PyInstaller."""
    os.makedirs(DIST_DIR, exist_ok=True)
    clean_ver = version.strip()
    exe_stem = f"BuckshotRouletteAI-{clean_ver}-windows-x64"
    bridge_src = os.path.join(ROOT_DIR, "bridge", "telemetry_tree.gd")
    icon_src = os.path.join(ROOT_DIR, "docs", "assets", "app.ico")
    entry_src = os.path.join(ROOT_DIR, "main.py")

    if not os.path.isfile(bridge_src):
        raise FileNotFoundError(f"Missing bridge script: {bridge_src}")

    spec_dir = os.path.join(BUILD_DIR, "pyinstaller_spec")
    work_dir = os.path.join(BUILD_DIR, "pyinstaller_work")
    os.makedirs(spec_dir, exist_ok=True)

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        exe_stem,
        "--distpath",
        DIST_DIR,
        "--workpath",
        work_dir,
        "--specpath",
        spec_dir,
        "--add-data",
        f"{bridge_src}{os.pathsep}bridge",
    ]
    if os.path.isfile(icon_src):
        cmd.extend(["--icon", icon_src, "--add-data", f"{icon_src}{os.pathsep}docs{os.sep}assets"])

    for mod in PYINSTALLER_EXCLUDES:
        cmd.extend(["--exclude-module", mod])

    cmd.append(entry_src)

    print("Running PyInstaller:", " ".join(cmd))
    subprocess.run(cmd, cwd=ROOT_DIR, check=True)

    out_exe = os.path.join(DIST_DIR, f"{exe_stem}.exe")
    if not os.path.isfile(out_exe):
        raise RuntimeError(f"Expected built exe not found: {out_exe}")

    if run_selftest:
        print(f"Running frozen exe selftest: {out_exe} --selftest")
        res = subprocess.run([out_exe, "--selftest"], capture_output=True, text=True, timeout=60)
        if res.returncode != 0:
            raise RuntimeError(f"Exe selftest failed (rc={res.returncode}): {res.stdout}\n{res.stderr}")

    shutil.rmtree(BUILD_DIR, ignore_errors=True)
    return out_exe


def main() -> None:
    parser = argparse.ArgumentParser(description="Build release artifacts for buckshot-roulette-ai.")
    parser.add_argument("--version", default="v0.2.1", help="Release tag/version (default: v0.2.1)")
    parser.add_argument("--exe", action="store_true", help="Also build standalone single-file Windows .exe")
    parser.add_argument("--exe-only", action="store_true", help="Build only the standalone Windows .exe")
    parser.add_argument("--no-selftest", action="store_true", help="Skip running --selftest on built .exe")
    args = parser.parse_args()

    if not args.exe_only:
        out_zip = build_zip(args.version)
        print(f"Built source archive: {out_zip} ({os.path.getsize(out_zip) / 1024.0:.1f} KB)")

    if args.exe or args.exe_only:
        out_exe = build_exe(args.version, run_selftest=not args.no_selftest)
        print(f"Built standalone exe: {out_exe} ({os.path.getsize(out_exe) / (1024.0 * 1024.0):.2f} MB)")


if __name__ == "__main__":
    main()
