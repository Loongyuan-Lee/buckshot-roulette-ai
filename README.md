<div align="center">

![Buckshot Roulette AI Hero Banner](docs/assets/banner.png)

# Buckshot Roulette · AI Tactical HUD & Autopilot

**Expectimax Solver · Bayesian Probability Coach · Zero-Patch Godot 4 Single-Player Bridge**

[![Release](https://img.shields.io/github/v/release/Loongyuan-Lee/buckshot-roulette-ai?color=10b981&style=flat-square)](https://github.com/Loongyuan-Lee/buckshot-roulette-ai/releases)
[![CI](https://img.shields.io/github/actions/workflow/status/Loongyuan-Lee/buckshot-roulette-ai/ci.yml?style=flat-square&label=CI)](https://github.com/Loongyuan-Lee/buckshot-roulette-ai/actions)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3b82f6?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Dependencies](https://img.shields.io/badge/Dependencies-Zero-a855f7?style=flat-square)](#quick-start)
[![Platform](https://img.shields.io/badge/Platform-Windows-0ea5e9?style=flat-square)](https://github.com/Loongyuan-Lee/buckshot-roulette-ai)
[![License](https://img.shields.io/badge/License-MIT-fbbf24?style=flat-square)](LICENSE)

**English** | [简体中文](README.zh-CN.md)

</div>

---

> [!IMPORTANT]
> **Legitimate Ownership & Scope Notice**
>
> Please ensure that you have **purchased a legitimate copy of *Buckshot Roulette* through official channels (Steam)** before using this project.
> - This repository contains **zero game assets** and modifies **zero bytes** of `Buckshot Roulette.exe` (no binary patching, no memory injection, no HP/RNG tampering).
> - Designed strictly for **Single-Player** probability study, game-theory benchmarking, and AI decision coaching. Whenever a **Multiplayer (`MP_*`)** scene is detected, both telemetry and autopilot pause automatically.

> [!CAUTION]
> **VAC / Anti-Cheat Warning & Disclaimer (Use at Your Own Risk)**
>
> - **Never use in Multiplayer & Never run alongside Anti-Cheat games**: While *Buckshot Roulette* does not use VAC and this project performs zero memory injection or binary patching, global Win32 hotkeys (`RegisterHotKey`) and window-docking APIs (`SetParent`) may be heuristically flagged by third-party anti-cheat systems (**VAC, Easy Anti-Cheat / EAC, BattlEye, Riot Vanguard**, etc.). Always **close this tool completely** before launching any multiplayer or anti-cheat protected game.
> - **No Warranty / Zero Liability**: This software is provided **"AS IS"** for educational and single-player AI research purposes only. **All usage is strictly at your own risk** — the author and contributors accept **zero responsibility** for any VAC/anti-cheat flags, account bans, save corruption, or any other direct or indirect damages.

---

## Preview

<div align="center">

![Unified View Live Preview](docs/assets/preview-unified.png)
<sub><b>Unified View (融合视窗)</b> — Seamless borderless 16:9 game hosting paired with real-time bilingual Expectimax HUD & dark Win32 DWM chrome.</sub>

</div>

---

## Highlights

- **Zero-Patch Native Godot 4.1.1 Bridge**
  Uses Godot's native `--script` boot hook (`bridge/telemetry_tree.gd`) to stream real-time single-player state over localhost UDP (`127.0.0.1:19876`) with **zero OCR**, **zero manual input**, and **zero pointer scanning**. Steamworks, achievements, and save files remain untouched.
- **Dual Workspace Modes (`Unified View` & `Floating HUD`)**
  A centered dark launcher modal lets you pick **Unified View** (single integrated window embedding the 16:9 game with non-blocking resize, `F11` fullscreen, and synchronized exit) or **Floating HUD** (always-on-top translucent overlay with `F9` compact bar). Switch between both modes live at any time.
- **Exact Expectimax + Bayesian Probability Engine**
  - Exact combinatorial `ShellTracker` handling **Inverter on unknown shells** (tracking pre-inversion correlation), **Burner Phone** Bayesian conditioning, **3-state Handcuffs** anti-stunlock rules, **Classic Round 3 defibrillator wire-cut**, and **8-slot item overflow** across reloads.
  - Precomputed **Value-Iteration Reload Equity Table** modeling Player's first-move advantage on every new magazine.
  - Iterative-deepening search with exact **Steam `v2.2.0.6` `DealerIntelligence`** modeling (Classic 50/50 coin-flip vs. Double or Nothing majority rule), plus a retained Minimax `rational` opponent branch for future defensive / smarter-Dealer research.
- **Dual Intel Modes & Real-Time Bilingual UI (`EN / 中文`)**
  - **Deductive (`推理模式`)**: Strictly conceals unrevealed shell order; computes the mathematical optimal move using only public counts and player-revealed Magnifying Glass / Burner Phone info.
  - **GOD Mode (`GOD模式`)**: Full single-player sequence read for replay analysis and deterministic lethal combo routing.
  - One-click **`EN / 中文`** toggle translating the entire HUD, items, phase badges, solver labels, coach reasoning, and autopilot logs live.
- **Full-Lifecycle Single-Player Autopilot (`F10`)**
  Press `F10` at **any screen** to hand off seamlessly: skip intro splash → start single-player → bathroom mode choice (Endless / Classic) → kick doors → sign waiver (`AI`) → grab & place items into empty table slots → optimal combat moves & Adrenaline steals → briefcase latches / ending / retry.

---

## System Architecture

```mermaid
flowchart LR
    subgraph Game["Steam Buckshot Roulette (Godot 4.1.1, Unmodified .exe)"]
        SP["Single-Player Nodes<br/>RoundManager / ShellSpawner / ItemManager"]
        BR["bridge/telemetry_tree.gd<br/>Single-Player Guard (MP Auto-Paused)"]
        SP <--> BR
    end

    subgraph App["Python 3.10+ Local App (Zero External Dependencies)"]
        TEL["engine/telemetry.py<br/>DualModeSynchronizer (Deductive / GOD)"]
        SOL["engine/solver.py<br/>Iterative-Deepening Expectimax + DP Reload Table"]
        COA["engine/coach.py + engine/i18n.py<br/>Bilingual Probability & Strategy Coach"]
        HUD["ui/overlay.py + ui/win32_utils.py<br/>Unified View Docker / Floating HUD / DWM Dark Chrome"]
        TEL --> SOL --> COA --> HUD
        TEL --> HUD
    end

    BR -- "UDP 127.0.0.1:19876 (State JSON)" --> TEL
    HUD -- "UDP 127.0.0.1:19877 (Autopilot Action)" --> BR
```

---

## Empirical Benchmark

Paired-seed 100-round Monte Carlo evaluation (`engine/simulator.py`) under **strict fair hidden-shell conditions** (Double or Nothing, 4 HP, 3 items/load, vs. exact Steam `v2.2.0.6` Dealer AI):

| Agent Policy | Wins / Games | Empirical Win Rate | Gain vs. Baseline |
|---|---:|---:|---:|
| **Expectimax Optimal Solver (`OptimalSolver`)** | **89 / 100** | **89.0%** | **+44.0%** |
| Standard Human-Heuristic Baseline (`simple_human_policy`) | 45 / 100 | 45.0% | — |

---

## Quick Start

### Requirements
- **OS**: Windows 10 / 11 (x64)
- **Game**: Legitimate Steam installation of *Buckshot Roulette* (`v2.2.x`, Godot 4.1.1)
- **Python**: **Not required** if using the standalone `.exe` release (Python 3.10+ stdlib-only if running from source)

### Option 1: Standalone Windows `.exe` — Out of the Box (Recommended)
1. Download **`BuckshotRouletteAI-v0.2.1-windows-x64.exe`** from [GitHub Releases](https://github.com/Loongyuan-Lee/buckshot-roulette-ai/releases) (**no Python, no installation, no unzip needed**).
2. Double-click the `.exe` → choose **Unified View** or **Floating HUD** → click **▶ Launch Game** (Steam path is auto-detected, and the Godot bridge script is automatically synced to `%LOCALAPPDATA%\BuckshotRouletteAI\bridge\`).

> [!NOTE]
> Because this open-source `.exe` is built automatically by GitHub Actions without a commercial code-signing certificate, Windows SmartScreen may show a first-run prompt (*"More info → Run anyway"*). You can also audit the build workflow in [.github/workflows/release.yml](.github/workflows/release.yml) or run directly from source below.

### Option 2: Run From Source (Python 3.10+, Zero Dependencies)
```powershell
git clone https://github.com/Loongyuan-Lee/buckshot-roulette-ai.git
cd buckshot-roulette-ai
python main.py
```

### Optional: Launch Directly From Steam's Play Button
Click **Steam Flag** (`Steam启动项`) in the HUD to copy the launch flag:
```text
--script "<path-to-repo>\bridge\telemetry_tree.gd"
```
Paste it into **Steam → Right-click Buckshot Roulette → Properties → General → Launch Options**. Clear the launch option anytime to revert completely.

---

## Controls & Hotkeys

| Hotkey | Action | Scope |
|---|---|---|
| **`F10`** | Toggle Full-Lifecycle Single-Player Autopilot (Start / Emergency Stop) | Global |
| **`F9`** | Toggle Compact Corner Bar (`Floating HUD` mode) | Global |
| **`F8`** | Hide / Show HUD Window | Global |
| **`F11`** | Toggle Fullscreen (`Unified View` mode) | Window |

---

## Repository Structure

```text
├── main.py                      # Application entry point
├── bridge/
│   └── telemetry_tree.gd        # Godot 4.1.1 single-player telemetry & autopilot bridge
├── engine/
│   ├── i18n.py                  # ZH / EN localization dictionary & formatters
│   ├── items.py                 # 9-item definitions & reload carry-over equity
│   ├── state.py                 # Exact rule state machine & Bayesian ShellTracker
│   ├── dealer_ai.py             # Steam v2.2.0.6 DealerIntelligence policy model
│   ├── solver.py                # Memoized Iterative-Deepening Expectimax + DP table
│   ├── coach.py                 # Bilingual probability & strategy explanation engine
│   ├── telemetry.py             # Bidirectional UDP client, sync & Steam path locator
│   └── simulator.py             # Paired-seed Monte Carlo benchmark suite
├── ui/
│   ├── overlay.py               # Launcher modal, Unified View & Floating HUD
│   └── win32_utils.py           # DPI, DWM dark titlebar, Win32 docker & hotkeys
├── scripts/
│   └── build_release.py         # Release zip packager
├── docs/assets/                 # README banner & live preview screenshots
├── tests/
│   └── test_engine.py           # 23 unit, solver, telemetry, HUD & benchmark tests
└── .github/workflows/           # Automated CI & tag-triggered GitHub Releases
```

---

## Development & Testing

```powershell
# Run full automated test suite (23 tests)
python -m unittest tests/test_engine.py -v

# Build standalone Windows .exe + source archive under dist/ (requires PyInstaller)
pip install pyinstaller
python scripts/build_release.py --version v0.2.1 --exe
```

---

## Disclaimer & License

- *Buckshot Roulette* is the intellectual property of **Mike Klubnika** and **CRITICAL REFLEX**. This project is an independent, non-commercial, open-source AI research tool unaffiliated with the original creators.
- Released under the [MIT License](LICENSE).
