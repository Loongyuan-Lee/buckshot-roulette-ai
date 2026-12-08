## Buckshot Roulette AI `v0.2.0`

> **Notice / 使用须知**: Please ensure you have purchased a legitimate copy of **Buckshot Roulette** on Steam. This project is a strictly single-player, zero-patch research & AI decision companion (auto-paused in multiplayer).
> 请确认你已经通过正规渠道（Steam）购买了《恶魔轮盘》游戏本体。本项目仅面向单人模式用于博弈论与概率决策研究，不修改游戏本体文件，多人联机房间自动静默。

### Highlights / 核心亮点

- **Unified View & Floating HUD (`融合视窗 / 独立浮窗`)**: Centered dark launcher modal on startup with instant live switching; Unified View embeds borderless 16:9 Buckshot Roulette seamlessly beside the AI HUD (`F11` fullscreen, synchronized exit).
- **Zero-Patch Godot 4.1.1 Bridge**: Connects via native `--script` over localhost UDP (`127.0.0.1:19876/19877`) — 0 bytes of `Buckshot Roulette.exe` modified, zero OCR, zero manual entry.
- **Expectimax Solver & Bilingual Coach (`ZH / EN`)**: Switch live between **Deductive (`推理模式`)** and **GOD Mode (`GOD模式`)** with real-time Bayesian probability breakdowns, 3-column zero-overlap win-rate rankings, live round (`1/3 ~ 3/3`), and cash tracking.
- **Full-Lifecycle Single-Player Autopilot (`F10`)**: Seamless handoff at any screen — splash, main menu, bathroom/pills, waiver signing (`AI`), item grab & grid placement, optimal combat combos, and victory/retry.

### Quick Start / 快速运行

1. Download and unzip `buckshot-roulette-ai-v0.2.0-windows.zip` (requires Windows + Python 3.10+, zero third-party packages).
2. Run `python main.py` (or `pythonw main.py` to launch without a console window).
3. Pick **Unified View** or **Floating HUD**, click **▶ Launch Game**, and press **`F10`** anytime to toggle autopilot.
