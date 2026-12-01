# Windows 支持规划

> 状态：0.5.0 已实现；Windows CI 与 Windows VM 手工验收完成后标记为正式支持。
>
> 目标版本：0.5.0（Windows 桌面版原生支持）。
>
> 适用基线：0.4.0（Environment Doctor 已发布）。
>
> 修订：2026-12-01 — 采用“系统原生能力 + 手输兜底 + Windows CI 先跑”的最小成熟路径。

## 1. 背景

Rocky Workbench 目前主要在 macOS 上开发和验证，Linux 只覆盖了部分运行路径；Windows 尚未进入 CI，也没有做过完整的用户旅程验收。

0.4.0 引入 Environment Doctor 后，Windows 的缺口不再只是“UI 能不能打开”，而是：

- 添加代码目录依赖 macOS 的 `osascript`；
- Git 子进程没有显式 UTF-8 解码，中文路径/分支可能乱码；
- Git for Windows 的长路径、凭据管理器、换行符需要标准配置；
- 路径大小写不敏感，目录/仓库可能重复加入；
- CLI 输出在非 UTF-8 控制台可能直接报错；
- Doctor 的修复文案（`export`、`brew install`）和磁盘分组带有 POSIX 假设；
- CI、README、PyPI classifier 都没有声明 Windows。

目标不是“让代码在 Windows 上勉强启动”，而是让 Windows 用户能完成与 macOS 相同的主流程：安装、启动、添加目录、查看仓库、同步、Doctor。

## 2. 目标与非目标

### 2.1 目标

| 编号 | 目标 |
|---|---|
| G1 | Windows 10/11 x64 桌面版可安装、启动、打开 Web UI |
| G2 | 添加目录支持系统原生选择器；选择器不可用时手输路径仍然可用 |
| G3 | status / sync 在含空格、中文、常见长路径的仓库上可用 |
| G4 | 同一目录不同大小写不会重复加入 catalog |
| G5 | Doctor 在 Windows 上给出正确的盘符、工具和修复建议 |
| G6 | Windows CI 覆盖单元/集成测试，`ci-ok` 通过 |
| G7 | README、SECURITY、PyPI classifier 明确声明 Windows 支持 |
| G8 | macOS/Linux 现有行为不回归 |

### 2.2 非目标

| 不做 | 原因 |
|---|---|
| WSL / MSYS2 运行 | 目标是原生 Windows，不把环境问题转嫁给 WSL |
| Windows 7 / Server Core GUI | 版本过旧或无桌面会话，维护成本高 |
| ARM64 原生验证 | 首版只承诺 x64；后续按需求扩展 |
| Windows Service / MSI 安装器 / 自动更新 | 首版用 `pipx` / `pip`，不做安装器 |
| 完整 3.11–3.14 Windows 矩阵 | 首版只跑 3.13，版本覆盖由 Ubuntu 矩阵承担 |
| >260 字符路径的绝对保证 | 依赖系统长路径开关和 Git 配置，首版只做 best-effort |
| 把原生 GUI 选择器放进 CI | CI 无交互桌面，GUI 只做命令构造测试 + 人工 VM 验收 |
| 引入 `pywin32`、Tkinter 作为运行时依赖 | 保持 stdlib-only；避免可选依赖导致的启动失败 |

## 3. 用户体验原则

Windows 支持的好坏，主要不取决于“能不能跑”，而取决于失败时用户是否知道下一步。

### 3.1 不中断主流程

- **手输路径是正式能力，不是降级补丁**；
- 原生选择器失败时，不关闭“新建仓库”弹窗，不清空已填字段；
- 用户可以直接在下方输入 `C:\...` 继续，不需要重新打开弹窗。

### 3.2 错误可恢复

- 错误显示在目录字段下方，同时把焦点移到路径输入框；
- 不使用只有 toast 的错误提示，因为 toast 消失后用户不知道去哪里操作；
- 原始 PowerShell/Git 错误只写日志或折叠详情，不直接把英文堆栈甩给用户；
- 取消选择不是错误：关闭弹窗、保持表单、不写 catalog。

### 3.3 状态明确

| 状态 | UI |
|---|---|
| idle | “选择目录…”按钮可用 |
| opening | 按钮禁用，文案“等待系统选择…” |
| cancelled | 恢复 idle，无错误，保留表单 |
| failed | 显示本地化错误 + 手输提示 + 焦点到输入框 |
| selected | 添加目录成功，刷新目录列表 |

同一时间只允许一个选择器，避免重复弹窗（现有 `_FOLDER_PICK` 锁保留）。

### 3.4 一致性

- Web UI、CLI、Doctor 对同一路径使用同一种展示方式；
- Windows 路径显示反斜杠，不强制转 `/`；
- 错误码由后端返回，前端按语言映射，不依赖后端英文文案；
- 路径复制、长路径换行、空格路径都要可读。

### 3.5 低惊吓

- 不在添加目录时自动执行 Git fetch；
- 不因选择器失败弹出系统错误框；
- 不修改用户全局 Git 配置（只在子进程加 `-c`）；
- 不读取环境变量值，不打印敏感信息；
- 不自动打开浏览器以外的外部程序。

### 3.6 可访问性

- 选择器按钮有明确 `aria-label`；
- 错误区域 `role="alert"` / `aria-live="polite"`；
- 失败后焦点进入路径输入框；
- 打开系统对话框时按钮 `disabled`，完成后恢复；
- 键盘可完成“手输 + 添加目录”全流程。

## 4. 用户旅程

### 4.1 首次启动

```text
pipx install rocky-workbench
rocky-workbench serve
→ http://127.0.0.1:8765/
→ 空状态：还没有代码目录
→ “选择目录…” 或 “手动输入路径”
```

期望：

- 不出现 `osascript` 相关错误；
- 不出现未捕获异常/白屏；
- 若 Windows 防火墙提示，只绑定 127.0.0.1，文档说明允许本地访问。

### 4.2 添加目录：原生选择器

```text
新建仓库 → 选择目录… → 系统文件夹对话框
→ 选择 C:\Users\me\code
→ 目录加入列表 → 继续选择仓库
```

验收：

- 中文/空格路径正常返回；
- `C:\` 根目录不会被错误截断为 `C:`；
- 取消不写 catalog；
- 选择成功后保留弹窗内其他输入。

### 4.3 添加目录：选择器不可用

```text
选择目录… → 失败
→ 字段下方提示：
   “无法打开系统选择窗口。请在下方的目录路径中输入完整路径，例如 C:\Users\you\code。”
→ 焦点进入路径输入框
→ 用户输入路径 → 添加目录
```

这是必须覆盖的正常路径，不是异常兜底。

### 4.4 同步

```text
选择仓库 → 查看状态 → 同步
```

期望：

- 含空格/中文的仓库路径不报编码错误；
- 脏工作区跳过，提示原因；
- behind 仓库只做 fast-forward；
- 不弹 Git 凭据窗口（`GCM_INTERACTIVE=Never`）；
- 长路径在开启 `core.longpaths` 后可操作。

### 4.5 Doctor

```text
环境体检 → 开始检查
→ 工具链、目录、仓库、磁盘、端口、证书
→ 需要处理项可复制修复
```

期望：

- 不出现 `osascript`、`export`、`brew install`；
- 磁盘按 `C:\` / `D:\` 分卷，不把多盘合并；
- Python 检查使用当前解释器，不依赖 PATH 里的 `python3`；
- 环境变量缺失提示是平台中性的，或给出 `set` / `$env:`；
- 网络关闭时远端检查显示 SKIP，不误报。

## 5. 平台支持矩阵

| 维度 | 支持级别 |
|---|---|
| Windows 10 21H2+ / Windows 11 x64 | 正式支持 |
| Windows Server Core | 仅手输路径，不承诺 GUI 选择器 |
| macOS | 现有支持，不回归 |
| Linux | 现有支持，不回归；手输路径为正式兜底 |
| Python | 3.11+；Windows CI 先测 3.13 |
| Git | Git for Windows 当前稳定版 |
| PowerShell | Windows PowerShell 5.1（系统自带） |
| 浏览器 | Edge / Chrome / Firefox 当前稳定版 |
| 终端 | Windows Terminal 推荐；旧控制台允许 `errors=replace` |
| 长路径 | best-effort，需系统长路径 + `core.longpaths` |
| UNC | best-effort，不作为首版验收门槛 |

## 6. 方案总览

采用最小成熟路径，不引入第三方运行时依赖：

```text
Web UI
  └─ POST /api/directories/pick
       └─ service.pick_directory
            ├─ macOS: osascript
            ├─ Windows: PowerShell + WinForms FolderBrowserDialog
            ├─ Linux: zenity/kdialog（可选）
            └─ 其他/失败: ConfigError → 手输路径

Git
  └─ git wrapper: UTF-8 + core.quotepath=false
       + Windows core.longpaths=true + GCM_INTERACTIVE=Never

Doctor
  └─ platform helpers: drive key / sys.executable / neutral fixes

CI
  └─ windows-latest + Python 3.13
```

### 6.1 为什么不引入跨平台 GUI 库

| 方案 | 问题 |
|---|---|
| Tkinter | 可选组件，部分 Python 发行版不含 Tk；服务器/无桌面会话不可用 |
| pywin32 | 第三方依赖，破坏 stdlib-only 承诺 |
| 浏览器 File System Access API | 浏览器安全模型不暴露绝对路径，服务端无法使用 |
| Electron/本地 agent | 体量过大，和当前本地 Web 架构不匹配 |

结论：**各平台用系统原生对话框，失败时手输**。这是依赖最少、行为最可解释的方案。

## 7. 详细设计

### 7.1 文件夹选择器

#### 7.1.1 平台分派

| 平台 | 行为 |
|---|---|
| `darwin` | 保留现有 `osascript` |
| `win32` | PowerShell 5.1 + `System.Windows.Forms.FolderBrowserDialog` |
| Linux | 检测 `zenity`/`kdialog`；没有则 `ConfigError` |
| 其他/未知 | `ConfigError`，提示手输 |

`choose_folder` 的职责保持单一：返回绝对路径，或抛出 `FolderCancelled` / `ConfigError`。不在选择器内部写 catalog。

#### 7.1.2 Windows 调用协议

```text
powershell.exe -NoProfile -STA -Command <fixed script>
```

约束：

- 固定脚本，不把用户路径拼进 PowerShell 字符串；
- 默认目录通过环境变量传入，脚本读取环境变量；
- 设置 `[Console]::OutputEncoding = [Text.Encoding]::UTF8`；
- 取消返回约定退出码，映射 `FolderCancelled`；
- 超时 120 秒，超时映射 `ConfigError`；
- 输出只取最后一行路径，去掉首尾空白；
- 去掉尾部 `\`，但 `C:\`、`\\server\share\` 根路径要保留。

#### 7.1.3 错误分类

| 情况 | 异常 | UI 行为 |
|---|---|---|
| 用户取消 | `FolderCancelled` | 关闭等待态，无错误，保留表单 |
| PowerShell 不存在 | `ConfigError` | inline 错误 + 手输提示 |
| 无 GUI/远程会话 | `ConfigError` | inline 错误 + 手输提示 |
| 超时 | `ConfigError` | inline 错误 + 重试/手输 |
| 路径为空/无效 | `ConfigError` | inline 错误 + 焦点输入框 |
| 添加目录失败 | `ConfigError` | 保留表单，显示原因 |

#### 7.1.4 UI 行为

“新建仓库”弹窗中：

- “选择目录…”按钮始终存在；
- “目录路径”输入框始终可见，不隐藏在“高级”里；
- 点击选择后按钮 `disabled`，显示“等待系统选择…”；
- 失败后在输入框下方显示本地化错误，`role="alert"`；
- 焦点自动进入输入框；
- 用户手输后点击“添加目录”，走与选择器成功相同的校验路径；
- 选择器成功与手输成功都只调用一次 `add_directory`。

#### 7.1.5 安全

- 不执行用户输入拼接出的 PowerShell；
- 默认路径只作为环境变量传给固定脚本；
- 不读取/回显目录内容；
- 选择器结果只用于添加目录；
- 日志不打印完整路径以外的敏感信息（路径本身是本地数据）。

### 7.2 Git 兼容

#### 7.2.1 子进程

- `encoding="utf-8"`；
- `errors="replace"`；
- 不使用 `shell=True`；
- 继续 `GIT_TERMINAL_PROMPT=0`；
- Windows 增加 `GCM_INTERACTIVE=Never`，避免凭据管理器弹窗。

#### 7.2.2 Git 配置

在子进程参数中加，不修改用户全局配置：

```text
-c core.quotepath=false
-c core.longpaths=true   # Windows
-c advice.detachedHead=false
```

`core.quotepath=false` 让非 ASCII 路径不被八进制转义；`core.longpaths=true` 让 Git for Windows 尝试处理长路径。最终仍受系统长路径设置限制。

#### 7.2.3 输出解析

- 只解析稳定的 porcelain/rev-parse 输出；
- 不依赖本地化错误文案；
- 错误归类继续用 `detail_code`；
- `splitlines()` / `.split()` 已能处理 `\r\n`，保留；
- `last_line` 继续作为兜底，但不把 Git 英文错误直接暴露给最终用户。

#### 7.2.4 CRLF

- 应用不修改用户全局 `core.autocrlf`；
- CI 设置 `core.autocrlf=false`，避免测试仓库换行差异；
- 文档提示：如果仓库本身依赖 CRLF，按仓库 `.gitattributes` 处理。

### 7.3 路径与 catalog

#### 7.3.1 展示与比较分离

- 展示使用用户原始路径（`C:\Users\me\code`）；
- 比较使用 `os.path.normcase`，只在 Windows 生效；
- 不把数据库里的路径统一改小写；
- `Path.resolve()` 仍用于校验和去重，但不能用结果覆盖展示值。

#### 7.3.2 唯一性

- 目录：同一路径不同大小写视为同一目录；
- 仓库：同一目录下 repo 名不同大小写视为同名；
- 仅比较时规范化，写入仍保留原始大小写；
- 现有 SQLite 唯一约束保留，应用层增加平台感知检查。

#### 7.3.3 特殊路径

- 空格：URL/JSON 正常编码，UI 不截断；
- 中文：UTF-8 全链路；
- UNC：`\\server\share\...` 作为 best-effort，不在首版承诺；
- 长路径：`core.longpaths` + 文档，不做 `\\?\` 手工前缀；
- 保留设备名/非法字符由文件系统保证，应用不凭空创建目录。

### 7.4 CLI 与终端

- Windows 推荐 `py -3 -m workbench ...` 或安装后的 `rocky-workbench ...`；
- `PYTHONUTF8=1` 写入文档和 CI；
- CLI 启动时对 stdout/stderr 使用 `errors="replace"`，避免中文路径/`·` 导致崩溃；
- JSON 输出保持 UTF-8，不依赖控制台代码页；
- 不引入颜色库；现有输出保持纯文本。

### 7.5 Doctor

| 检查 | Windows 行为 |
|---|---|
| tools | `shutil.which` 识别 `.exe/.cmd`；Python 用 `sys.executable` |
| dirs | 用 `os.scandir()` 实际读取，替代不可靠的 `os.access` |
| repos | 走统一 Git wrapper，继承 UTF-8/长路径配置 |
| env | 只判断存在性；修复文案平台中性或 `set`/`$env:` |
| ports | socket 检查，跨平台 |
| certs | `openssl` 不存在时 SKIP，不强制安装 |
| disk | Windows 用盘符/UNC 作为卷键；POSIX 用 `st_dev` |
| network | `git ls-remote` + `gh`，继承 Git 配置与超时 |

UI 保持现有异常优先结构；只改错误文案和磁盘分组，不重做页面。

#### 7.5.1 修复文案

禁止在 Windows 上出现：

```text
export KEY=...
brew install ...
osascript ...
```

统一为：

- 平台中性：`Set KEY in the environment that launches workbench`；
- 或按平台生成：Windows `set KEY=...` / `$env:KEY=...`；
- 工具安装：优先官方安装器/winget，无法判断时用“安装并加入 PATH”。

### 7.6 Server / UI

- 继续只绑定 `127.0.0.1`；
- Windows 防火墙可能提示，仅允许本地访问；
- `KeyboardInterrupt` 在 Windows 控制台可用，保留；
- 静态文件路径大小写按 Windows 规则处理，补测试；
- SSE 流式输出不变；
- 路径占位符改为 OS 中立或按平台显示；
- 手输路径是正式入口，不隐藏在弹窗深处。

### 7.7 测试与 CI

#### 7.7.1 先加 Windows CI

```yaml
matrix:
  include:
    - os: windows-latest
      python-version: "3.13"
```

步骤：

- `git config --global core.autocrlf false`；
- `git config --global core.longpaths true`；
- 保留 `PYTHONUTF8=1`；
- 运行现有 unittest；
- `ci-ok` 聚合不变，分支保护仍只认 `ci-ok`。

#### 7.7.2 新增测试

| 测试 | 目的 |
|---|---|
| 选择器平台分派 | mock runner，验证 macOS/Windows/Linux 命令构造 |
| 选择器取消/缺失/超时 | 异常映射正确，不写 catalog |
| Git 子进程参数 | UTF-8、`core.quotepath`、Windows `core.longpaths` |
| 路径大小写去重 | `C:\Code` 与 `c:\code` 不重复 |
| 中文/空格路径 | status/sync 不崩 |
| Doctor 盘符 | 两个盘符不被合并 |
| CLI UTF-8 | 中文路径输出不抛异常 |
| Server 生命周期 | 临时目录/SQLite 锁清理 |

#### 7.7.3 测试环境注意事项

- 不在 Windows 上 `os.environ.clear()`，避免清掉 `SYSTEMROOT`；
- 临时目录清理容忍 SQLite/WAL 文件锁；
- 不依赖 GUI；选择器只测命令构造；
- Git 测试统一设置 `core.autocrlf=false`；
- 不把“英文 Git 错误文案”写进断言。

### 7.8 打包与文档

- `pyproject.toml` 增加 `Operating System :: Microsoft :: Windows`；
- README / README.zh-CN：
  - Windows 支持范围；
  - 文件夹选择器与手输路径；
  - `%APPDATA%\rocky-workbench\`；
  - `py -3` / `pipx` 命令；
  - 防火墙、长路径、Windows Terminal 说明；
- `SECURITY.md` 更新选择器实现；
- `docs/release.md` 的 1.0 gate 增加“Windows CI + 手工 VM 验收”；
- CHANGELOG 在 0.5.0 记录 Windows 支持。

## 8. 安全与隐私

- PowerShell 固定脚本 + 环境变量，不拼接用户输入；
- 不读取环境变量值，只判断存在性；
- 不把路径、Git 输出、PowerShell 错误上传到任何服务；
- 不引入遥测；
- 继续只绑定 localhost；
- 不修改系统/全局 Git 配置；
- 不把 DSN、token、密码写入 manifest 或日志；
- 选择器失败不写 catalog，取消不产生副作用。

## 9. 兼容性与发布

| 项 | 方案 |
|---|---|
| 版本 | 0.5.0 minor |
| 发布方式 | PR + `ci-ok` + tag，沿用现有 release workflow |
| 平台开关 | 不需要 feature flag，按平台分派 |
| 回滚 | 回退平台选择器提交即可；手输路径始终可用 |
| 数据迁移 | 无；SQLite schema 不变 |
| 文档 | README/SECURITY/release/CHANGELOG 同步 |
| 支持级别 | 首版“Windows 桌面版正式支持”；Server Core 仅手输 |

## 10. 实施阶段

### P0：能跑（必须）

| 项 | 验收 |
|---|---|
| Windows CI 3.13 | 新增 job，测试真实执行 |
| 选择器分派 + 手输兜底 | 选择成功/取消/失败/手输四条路径 |
| Git UTF-8 + 长路径 | 中文/空格路径 status/sync |
| 打包/文档 | classifier + README/SECURITY |
| 错误本地化 | 不直接显示 PowerShell/Git 原始错误 |

### P1：好用（必须）

| 项 | 验收 |
|---|---|
| 路径大小写去重 | 同目录不同大小写只出现一次 |
| CLI UTF-8 | 中文路径输出不崩 |
| Doctor 盘符/sys.executable | 多盘不合并；Python 检查正确 |
| Doctor 修复文案 | 无 `export`/`brew`/`osascript` |
| 测试清理 | Windows CI 稳定，不因文件锁红 |

### P2：边界（可后置）

- UNC 路径 best-effort；
- >260 字符路径验证；
- Windows Server Core 手输体验；
- 更多 Windows Python 版本矩阵；
- 可选 `winget` 安装说明。

## 11. 验收清单

### 11.1 自动化

- Windows CI 3.13 全绿；
- `ci-ok` 通过；
- macOS/Linux 现有 53 项测试不回归；
- ruff / node / ci_checks / build 通过。

### 11.2 Windows VM 手工验收

1. 干净 Windows 11 VM，安装 Python + Git + pipx；
2. `pipx install rocky-workbench`；
3. `rocky-workbench serve`，浏览器打开；
4. 原生选择器添加 `C:\Users\...\code`；
5. 取消选择，确认无目录写入；
6. 模拟 PowerShell 不可用，确认手输路径可用；
7. 添加含空格/中文路径仓库；
8. 脏仓库同步跳过，behind 仓库 fast-forward；
9. Doctor 检查通过，磁盘按盘符显示；
10. 远端开关关闭/开启行为正确；
11. CLI 中文路径输出不崩；
12. 防火墙仅本地访问。

### 11.3 Definition of Done

- 所有 P0/P1 项完成；
- 文档与实现一致；
- Windows VM 手工验收记录归档；
- 没有已知的阻断级 Windows 问题；
- macOS/Linux 无回归；
- 发布 0.5.0 后 PyPI/README 明确支持 Windows。

## 12. 风险与缓解

| 风险 | 影响 | 缓解 |
|---|---|---|
| PowerShell 不可用/执行策略限制 | 选择器失败 | 手输路径；错误可恢复 |
| 无 GUI/远程会话 | 无法弹窗 | 手输路径；文档说明 |
| CI 无桌面，GUI 无法自动测 | 回归风险 | mock 命令构造 + Windows VM 手工清单 |
| Git 输出编码不一致 | 中文路径乱码 | 显式 UTF-8 + errors=replace |
| CRLF 导致测试/仓库差异 | 状态误判 | CI `autocrlf=false`；尊重仓库 `.gitattributes` |
| 长路径受系统限制 | checkout 失败 | `core.longpaths=true`；文档；不作为首版硬保证 |
| 大小写不敏感导致重复 | catalog 重复 | `normcase` 比较；平台测试 |
| SQLite/杀毒软件文件锁 | 测试/运行失败 | 及时关闭连接；测试清理容忍；`busy_timeout` 评估 |
| Windows 防火墙提示 | 用户困惑 | 文档说明仅 localhost |
| 范围膨胀到安装器/服务 | 延期 | 非目标明确；首版 pipx |

## 13. 待确认决策

| 问题 | 建议默认值 | 状态 |
|---|---|---|
| 支持范围 | Windows 10/11 x64 桌面版 | 待确认 |
| Python 版本 | 3.11+；CI 只测 3.13 | 待确认 |
| 选择器 | 原生优先，手输永远可用 | 待确认 |
| 长路径 | best-effort，不作为首版硬门槛 | 待确认 |
| Windows CI | 只加 3.13 | 待确认 |
| 安装方式 | pipx/pip，不做安装器 | 待确认 |
| Server Core | 仅手输，不承诺 GUI | 待确认 |

## 14. 交付记录

本文件只描述方案，不包含实现改动。实现分支建议从 `main` 新建 `feature/windows-support`，按 P0 → P1 → P2 提交，每个阶段独立 PR 或同一 PR 分步 review。
