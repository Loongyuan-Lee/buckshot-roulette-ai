<div align="center">

![Buckshot Roulette AI 封面图](docs/assets/banner.png)

# 恶魔轮盘 · Expectimax 智能策略视窗与单人自动托管

**Expectimax 博弈树求解 · 贝叶斯概率教练 · Godot 4 零改包单人实时桥接**

[![Release](https://img.shields.io/github/v/release/Loongyuan-Lee/buckshot-roulette-ai?color=10b981&style=flat-square)](https://github.com/Loongyuan-Lee/buckshot-roulette-ai/releases)
[![CI](https://img.shields.io/github/actions/workflow/status/Loongyuan-Lee/buckshot-roulette-ai/ci.yml?style=flat-square&label=CI)](https://github.com/Loongyuan-Lee/buckshot-roulette-ai/actions)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3b82f6?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Dependencies](https://img.shields.io/badge/第三方依赖-零依赖-a855f7?style=flat-square)](#快速上手)
[![Platform](https://img.shields.io/badge/平台-Windows-0ea5e9?style=flat-square)](https://github.com/Loongyuan-Lee/buckshot-roulette-ai)
[![License](https://img.shields.io/badge/协议-MIT-fbbf24?style=flat-square)](LICENSE)

[English](README.md) | **简体中文**

</div>

---

> [!IMPORTANT]
> **正版确认与使用边界声明**
>
> 使用本项目前，**请确认你已经通过正规渠道（Steam）购买了《恶魔轮盘（Buckshot Roulette）》游戏本体**。
> - 本仓库**不包含任何原版游戏素材**，运行过程中**不修改 `Buckshot Roulette.exe` 任何字节**（不打补丁、不注入进程内存、不篡改血量或随机数）。
> - 本项目严格限定用于**单人模式**的博弈论、贝叶斯概率推演与游戏 AI 决策学习研究；检测到**多人联机房间（`MP_*` 场景）**时，状态遥测与自动托管均会自动静默暂停。

> [!CAUTION]
> **VAC / 反作弊风险与免责警告（风险自担）**
>
> - **严禁用于多人联机，严禁与受反作弊保护的游戏同时运行**：尽管《恶魔轮盘》本体未接入 VAC 且本工具不修改游戏文件、不注入进程内存，但本程序使用了 Windows 全局热键（`RegisterHotKey`）与窗口嵌入 API（`SetParent`），在后台驻留时可能触发第三方反作弊系统（**VAC、Easy Anti-Cheat / EAC、BattlEye、Riot Vanguard** 等）的启发式误报。启动任何联网竞技或带反作弊的游戏前，**请务必彻底关闭本工具**。
> - **免责声明**：本软件按「**现状（AS IS）**」提供，仅作单人模式下的算法学习与博弈论研究用途。**使用本工具产生的一切后果均由使用者自行承担**，作者与贡献者不对任何账号异常、VAC / 反作弊封禁、存档损坏或其他直接/间接损失承担任何责任。

---

## 实机效果预览

<div align="center">

![融合视窗实机截图](docs/assets/preview-unified.png)
<sub><b>融合视窗（Unified View）实机截图</b> — 左侧 16:9 无边框无缝承载游戏画面，右侧贴合零重叠双语 AI 策略 HUD 与 Win32 暗黑标题栏。</sub>

</div>

---

## 核心特性

- **Godot 4.1.1 零改包原生直连**
  利用 Godot 原生 `--script` 机制（[bridge/telemetry_tree.gd](bridge/telemetry_tree.gd)）通过本地环回 UDP（`127.0.0.1:19876`）实时同步单人局全部状态——**零 OCR、零手动录入、零内存指针扫描**，Steam 成就与存档 100% 正常。
- **居中启动引导 + 双形态随时热切换（融合视窗 ｜ 独立浮窗）**
  - **融合视窗 (`Unified View`)**：单一大窗口左侧无缝嵌入 16:9 游戏画面、右侧固定贴合 HUD，支持非阻塞平滑缩放、`F11` 全屏以及关闭窗口时同步优雅退出游戏。
  - **独立浮窗 (`Floating HUD`)**：经典置顶半透明悬浮窗 + `F9` 精简角标条，适合先开游戏后开插件或多屏玩家。
  - 接入 Win32 DWM 暗色标题栏，选中与失焦均保持统一深色不刺眼；三列自适应网格与恒定高度排版，杜绝叠字与窗口跳动。
- **精确 Expectimax 求解 + 贝叶斯记牌引擎**
  - 完整建模全部 9 种道具与细节规则：精确追踪**盲用逆转器的原极性关联**、**一次性手机条件概率剔除**、**手铐三态防无限连**、**经典 R3 除颤器断线禁疗**以及**换弹 8 格道具溢出收益**。
  - 启动预计算**换弹先手价值表（Value Iteration）**与 Steam `v2.2.0.6` 原版 `DealerIntelligence` 行为模型（经典模式 50/50 抛硬币 vs 无尽模式按多数弹判断），并保留 Minimax `rational` 求解分支供后续强化恶魔研究。
- **双信息模式 & 中英双语实时切换（中文 / EN）**
  - **推理模式 (`Deductive`)**：严格屏蔽未公开弹序，仅用公开装弹数、双方桌面道具及玩家实际使用的放大镜/手机信息计算理论最高胜率与概率解析。
  - **GOD模式 (`GOD Mode`)**：单人复盘与研究视角，实时读取完整弹序并规划确定性必胜连招。
  - 启动窗与主界面均支持一键 **`中文 / EN`** 实时切换全部文案、道具名、推荐动作、执行日志与概率教练讲解。
- **全生命周期单人自动托管（`F10` 随时接手 / 急停）**
  从游戏启动那一刻起，无论停留在哪一屏，按 **`F10`** 即刻按实时阶段无缝接管：跳过开场动画 → 主菜单进单人 → 洗手间按设定选无尽加倍或经典模式 → 推门进桌 → 生死状自动签字（`AI`）→ 抽道具并自动放入空槽位 → 战斗回合按最优解用道具 / 肾上腺素偷取 / 开枪 → 奖金箱开锁 / 结算 / 死亡重开。

---

## 系统架构

```mermaid
flowchart LR
    subgraph Game["Steam 原版《恶魔轮盘》(Godot 4.1.1，零字节修改)"]
        SP["单人模式场景节点<br/>RoundManager / ShellSpawner / ItemManager"]
        BR["bridge/telemetry_tree.gd<br/>仅单人激活（联机房间自动静默）"]
        SP <--> BR
    end

    subgraph App["Python 3.10+ 本地桌面程序（零第三方依赖）"]
        TEL["engine/telemetry.py<br/>双模式同步器（推理模式 / GOD模式）"]
        SOL["engine/solver.py<br/>迭代加深 Expectimax + 换弹价值表"]
        COA["engine/coach.py + engine/i18n.py<br/>中英双语概率与策略指导教师"]
        HUD["ui/overlay.py + ui/win32_utils.py<br/>融合视窗 / 独立浮窗 / Win32 暗色标题栏"]
        TEL --> SOL --> COA --> HUD
        TEL --> HUD
    end

    BR -- "UDP 127.0.0.1:19876（实时状态 JSON）" --> TEL
    HUD -- "UDP 127.0.0.1:19877（自动托管指令）" --> BR
```

---

## 实战胜率基准测试

通过 [engine/simulator.py](engine/simulator.py) 在**严格隐藏弹序的公平黑盒条件**下进行 100 局同种子配对蒙特卡洛测试（无尽加倍模式，4 HP，每轮 3 道具，对抗 Steam `v2.2.0.6` 原版恶魔 AI）：

| 策略算法 | 胜场 / 总局数 | 实测胜率 | 对比基线净提升 |
|---|---:|---:|---:|
| **Expectimax 最优求解器 (`OptimalSolver`)** | **89 / 100** | **89.0%** | **+44.0%** |
| 普通玩家规则基线 (`simple_human_policy`) | 45 / 100 | 45.0% | — |

---

## 快速上手

### 环境要求
- **系统**：Windows 10 / 11（64 位）
- **游戏**：Steam 正版《恶魔轮盘》（`v2.2.x` / Godot 4.1.1）
- **Python**：使用 Release 单文件 `.exe` 时**无需安装 Python**（源码运行需 Python 3.10+，纯标准库零依赖）

### 方式一：下载开箱即用 Windows `.exe`（推荐，零门槛）
1. 前往 [GitHub Releases](https://github.com/Loongyuan-Lee/buckshot-roulette-ai/releases) 直接下载 **`BuckshotRouletteAI-v0.2.1-windows-x64.exe`**（**免装 Python、免解压、双击即用**）。
2. 双击运行 → 在居中浮窗选择 **融合视窗** 或 **独立浮窗** → 点击 **`▶ 启动游戏`** 即可自动定位 Steam 路径并直连（桥接脚本会自动持久化释放到 `%LOCALAPPDATA%\BuckshotRouletteAI\bridge\`）。

> [!NOTE]
> 由于开源单文件 `.exe` 由 GitHub Actions 自动构建且未购买商业代码签名证书，首次双击时 Windows Defender / SmartScreen 可能弹出提示（点击「更多信息 → 仍要运行」即可）。你也可以在 [.github/workflows/release.yml](.github/workflows/release.yml) 透明审查构建流程，或直接通过下方源码方式运行。

### 方式二：源码运行（Python 3.10+，零第三方依赖）
```powershell
git clone https://github.com/Loongyuan-Lee/buckshot-roulette-ai.git
cd buckshot-roulette-ai
python main.py
```

### 可选：直接通过 Steam「开始游戏」自动直连
点击界面上的 **`Steam启动项`** 按钮复制启动参数：
```text
--script "<项目路径>\bridge\telemetry_tree.gd"
```
粘贴到 **Steam 库 → 右键 Buckshot Roulette → 属性 → 通用 → 启动选项**。随时清空启动项即可 100% 还原。

---

## 快捷键一览

| 快捷键 | 功能 | 生效范围 |
|---|---|---|
| **`F10`** | 开启 / 急停全生命周期单人自动托管 | 全局 |
| **`F9`** | 切换精简悬浮条（独立浮窗模式） | 全局 |
| **`F8`** | 快速隐藏 / 显示窗口 | 全局 |
| **`F11`** | 切换全屏（融合视窗模式） | 融合视窗内 |

---

## 目录结构

```text
├── main.py                      # 程序入口
├── bridge/
│   └── telemetry_tree.gd        # Godot 4.1.1 全生命周期单人遥测与交互桥
├── engine/
│   ├── i18n.py                  # 中英双语词库与格式化器
│   ├── items.py                 # 9 种道具常量与换弹保留价值
│   ├── state.py                 # 精确状态机与贝叶斯 ShellTracker
│   ├── dealer_ai.py             # Steam v2.2.0.6 原版恶魔 AI 规则模型
│   ├── solver.py                # 记忆化迭代加深 Expectimax + 换弹价值表
│   ├── coach.py                 # 中英双语概率与策略讲解引擎
│   ├── telemetry.py             # 双向 UDP 客户端、双模式同步器与 Steam 路径探测
│   └── simulator.py             # 同种子蒙特卡洛胜率回测器
├── ui/
│   ├── overlay.py               # 启动选择浮窗、融合视窗 / 独立浮窗 HUD 与自动托管
│   └── win32_utils.py           # DPI 适配、DWM 暗色标题栏、Win32 窗口嵌合与热键
├── scripts/
│   └── build_release.py         # Release 压缩包一键打包脚本
├── docs/assets/                 # README 封面图与实机预览截图
├── tests/
│   └── test_engine.py           # 23 项自动化单元测试
└── .github/workflows/           # GitHub Actions CI 与 Tag 自动发布工作流
```

---

## 开发测试与打包

```powershell
# 运行全部 23 项自动化测试
python -m unittest tests/test_engine.py -v

# 本地打包 Windows 单文件 .exe + 源码压缩包（输出到 dist/，需安装 PyInstaller）
pip install pyinstaller
python scripts/build_release.py --version v0.2.1 --exe
```

---

## 免责声明与开源协议

- 《恶魔轮盘（Buckshot Roulette）》的版权与知识产权归原作者 **Mike Klubnika** 及发行商 **CRITICAL REFLEX** 所有。本项目为独立、非商业、开源的游戏 AI 决策研究工具，与原开发者无任何官方关联。
- 本项目采用 [MIT License](LICENSE) 开源协议。
