## Buckshot Roulette AI `v0.2.1`

> **Legitimate Ownership Notice / 正版确认**
> Please ensure you have purchased a legitimate copy of **Buckshot Roulette** through Steam. This tool contains zero game assets, modifies zero bytes of `Buckshot Roulette.exe`, and auto-pauses in multiplayer.
> 请确认你已经通过正规渠道（Steam）购买了《恶魔轮盘》游戏本体。本工具不含任何游戏素材、不修改游戏文件，且多人联机房间自动静默。

> **VAC / Anti-Cheat & Disclaimer / 反作弊与免责警告**
> **NEVER** use in Multiplayer and **NEVER** keep running alongside VAC / EAC / BattlEye / Vanguard-protected games — close this app completely before launching any online competitive title. Provided **"AS IS"** for single-player AI/probability research only; **all usage is strictly at your own risk** with zero liability to the author.
> **严禁用于多人联机，严禁与带 VAC / EAC / BattlEye / Vanguard 等反作弊的游戏同时运行**（启动其他联网游戏前请彻底关闭本程序）。本工具仅供单人模式研究学习，按「现状」提供，**一切使用风险与后果均由使用者自行承担**。

### Downloads / 下载说明

- **`BuckshotRouletteAI-v0.2.1-windows-x64.exe`** *(Recommended / 推荐)* — **Out-of-the-box standalone Windows executable** (no Python, no unzip needed; double-click and play).
  - *Note*: Unsigned open-source GitHub Actions build — if Windows SmartScreen prompts on first run, click **More info → Run anyway** (首次运行如遇 SmartScreen 拦截提示，点「更多信息 → 仍要运行」即可).
- **`buckshot-roulette-ai-v0.2.1-windows.zip`** — Lightweight source package for Python 3.10+ users (`python main.py`).

### What's New in `v0.2.1` / 更新内容

- **Standalone Out-of-the-Box `.exe`**: Automated PyInstaller packaging in GitHub Actions with custom multi-size icon (`docs/assets/app.ico`), persistent `%LOCALAPPDATA%\BuckshotRouletteAI\bridge\telemetry_tree.gd` extraction (so Steam Launch Options remain permanently valid across restarts), and automated `--selftest` verification on every release build.
- **VAC / Anti-Cheat & Full Liability Disclaimers**: Added prominent bilingual safety & legal disclaimers across READMEs and Release Notes.
- **Full `v0.2.x` Feature Set**: Unified View (`融合视窗`) & Floating HUD (`独立浮窗`), bilingual `ZH / EN` Expectimax solver & Bayesian coach (`推理模式` / `GOD模式`), Win32 DWM dark titlebar, `1/3 ~ 3/3` round progress, live cash, and `F10` full-lifecycle single-player autopilot.
