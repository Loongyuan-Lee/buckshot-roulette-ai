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
- **OS**: Windows 10 / 11
- **Python**: 3.10+ (standard library only — **zero `pip install` needed**)
- **Game**: Legitimate Steam installation of *Buckshot Roulette* (`v2.2.x`, Godot 4.1.1)

### Option 1: Download Pre-Packaged Release (Recommended)
1. Grab the latest `buckshot-roulette-ai-v0.2.0-windows.zip` from [GitHub Releases](https://github.com/Loongyuan-Lee/buckshot-roulette-ai/releases).
2. Extract anywhere and run `python main.py` (or `pythonw main.py` for no console window).
3. Choose **Unified View** or **Floating HUD**, then click **▶ Launch Game** (Steam install path is auto-detected).

### Option 2: Run From Source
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
│   └── test_engine.py           # 22 unit, solver, telemetry, HUD & benchmark tests
└── .github/workflows/           # Automated CI & tag-triggered GitHub Releases
```

---

## Development & Testing

```powershell
# Run full automated test suite (22 tests)
python -m unittest tests/test_engine.py -v

# Build a local Windows release zip archive under dist/
python scripts/build_release.py --version v0.2.0
```

---

## Disclaimer & License

- *Buckshot Roulette* is the intellectual property of **Mike Klubnika** and **CRITICAL REFLEX**. This project is an independent, non-commercial, open-source AI research tool unaffiliated with the original creators.
- Released under the [MIT License](LICENSE).
