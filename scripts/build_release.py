"""Build a clean, ready-to-run Windows release archive (`dist/buckshot-roulette-ai-<ver>-windows.zip`)."""

from __future__ import annotations

import argparse
import os
import zipfile

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST_DIR = os.path.join(ROOT_DIR, "dist")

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


def main() -> None:
    parser = argparse.ArgumentParser(description="Build release zip archive for buckshot-roulette-ai.")
    parser.add_argument("--version", default="v0.2.0", help="Release tag/version (default: v0.2.0)")
    args = parser.parse_args()
    out = build_zip(args.version)
    sz_kb = os.path.getsize(out) / 1024.0
    print(f"Built release archive: {out} ({sz_kb:.1f} KB)")


if __name__ == "__main__":
    main()
