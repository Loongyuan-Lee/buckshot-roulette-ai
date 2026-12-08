# Changelog

All notable changes to **buckshot-roulette-ai** are documented in this file.

## [0.2.1] - 2026-12-09

### Added
- **Out-of-the-Box Standalone Windows `.exe`**: Added automated PyInstaller single-file packaging (`BuckshotRouletteAI-<ver>-windows-x64.exe`) with zero Python prerequisite, custom multi-size app icon (`docs/assets/app.ico`), persistent `%LOCALAPPDATA%\BuckshotRouletteAI\bridge\telemetry_tree.gd` extraction for Steam Launch Options, and `--selftest` CI verification.
- **VAC / Anti-Cheat & Liability Disclaimers**: Added prominent bilingual VAC / anti-cheat warnings and "AS IS" risk disclaimers in `README.md`, `README.zh-CN.md`, and `RELEASE_NOTES.md`.

### Changed
- Removed redundant `.bat` launcher wrappers and cleaned unused imports / dead code across `engine/`, `ui/`, and `tests/`.

## [0.2.0] - 2026-12-09

### Added
- **Centered Launcher Modal**: Choose between **Unified View (`融合视窗`)** and **Floating HUD (`独立浮窗`)** on startup, with live mode switching anytime.
- **Unified View Window Docking**: Embeds the borderless 16:9 Buckshot Roulette viewport cleanly inside the left pane with non-blocking resize, `F11` fullscreen, and synchronized graceful exit on window close.
- **Bilingual UI & Coach (`ZH / EN`)**: Complete real-time Chinese & English switching across launcher, HUD, items, phase badges, solver labels, autopilot logs, and probability explanations (`engine/i18n.py`).
- **Live Cash & Round Progress**: Displays exact stage/round progress (`1/3 ~ 3/3`) and live cash (`$`).
- **Win32 DWM Dark Titlebar**: Locks obsidian dark titlebar in both focused and unfocused states.
- **Full-Lifecycle Single-Player Autopilot**: Seamless `F10` handoff from splash/menu -> bathroom/pills -> backroom -> waiver signing (`AI`) -> item grab & grid placement -> combat optimal moves -> briefcase/ending/retry.
- **GitHub Actions CI & Release Automation**: Automated Windows test CI and tag-triggered release `.zip` packaging.

### Changed
- Renamed modes to **Deductive (`推理模式`)** and **GOD Mode (`GOD模式`)**.
- Rebuilt candidate action ranking as a strict 3-column grid with constant non-jumping card heights.
- Improved 100% lethal tie-breaking in Expectimax solver to prioritize immediate kills/Handsaw over unnecessary healing.

### Fixed
- Fixed `ItemManager` grid placement stall caused by `moving == true` during item grab.
- Fixed Windows high-DPI clipping, child titlebar flicker, and `WS_EX_LAYERED` Vulkan embedding glitches.

## [0.1.0] - 2026-12-09

### Added
- Initial Expectimax + Iterative Deepening solver with precomputed reload DP value table and exact Bayesian `ShellTracker` (supporting blind Inverter correlation and Burner Phone conditioning).
- Exact Steam `v2.2.0.6` single-player `DealerIntelligence` model and Monte Carlo benchmark simulator (89.0% optimal vs 45.0% baseline across 100 paired games).
- Zero-patch Godot 4.1.1 `--script` single-player telemetry bridge (`bridge/telemetry_tree.gd`) with automatic multiplayer pause.
