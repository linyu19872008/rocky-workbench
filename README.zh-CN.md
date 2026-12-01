<div align="center">
  <img src="https://raw.githubusercontent.com/linyu19872008/rocky-workbench/main/workbench/web/icon.png" alt="Rocky Workbench" width="120">
  <h1>Rocky Workbench</h1>
  <p>
    <a href="https://github.com/linyu19872008/rocky-workbench/actions/workflows/ci.yml"><img src="https://github.com/linyu19872008/rocky-workbench/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
    <a href="https://pypi.org/project/rocky-workbench/"><img src="https://img.shields.io/pypi/v/rocky-workbench" alt="PyPI version"></a>
    <a href="https://github.com/linyu19872008/rocky-workbench/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  </p>
  <p><a href="https://github.com/linyu19872008/rocky-workbench/blob/main/README.md">English</a> | <strong>简体中文</strong></p>
</div>

## 这是什么

本机工作台：按清单把启用的仓库切到各自的目标分支，并且**只做快进**。页面和命令行读写同一份 SQLite 清单。

- 能做：按目录管理仓库、检查落后、快进同步、停用/移除清单记录（不删磁盘仓库）
- 不做：force push、自动合并分叉、碰清单外的目录、覆盖脏工作区
- 服务只监听本机（`127.0.0.1` / `localhost` / `::1`）
- 仓库名是 `rocky-workbench`；命令入口仍是 Python 包：`python3 -m workbench …`
- **页面**支持中文 / 英文（默认跟随浏览器语言，可在侧栏地球图标切换并记住）；**CLI、API 返回值与服务端日志仅英文**
- 英文说明见 [README.md](https://github.com/linyu19872008/rocky-workbench/blob/main/README.md)

## 快速开始

**环境**

- Python 3.11+，只用标准库
- 本机已安装 `git`，远端名为 `origin`
- 「选择目录…」在 macOS 用 `osascript`，Windows 用系统对话框；其他平台可直接手填路径
- 支持 Windows 10/11 x64；没有 `python3` 时用 `py -3 -m workbench …`

从 PyPI 安装：

```bash
pipx install rocky-workbench
rocky-workbench serve
```

或直接在本目录运行、不安装：

```bash
python3 -m workbench serve
```

浏览器打开 http://127.0.0.1:8765/ （终端会打印实际地址）。换端口：`python3 -m workbench serve --port 8766`。按 Ctrl+C 停止。

第一次清单是空的：

1. 点「新增」，选择代码目录（系统文件夹窗口或手填路径）。
2. 勾选要管的仓库，设目标分支（「保持当前」或「指定分支」），决定是否启用，再点「添加仓库」。
3. 点「检查更新」。默认只看本地已有的 `origin/*`；需要连远端时，在旁边下拉里选「同时拉取远端」。

目标分支候选项来自本地分支和已有的 `origin/*`（不访问远端），也可手写。「保持当前」会把目标写成 `stay`。

## 页面怎么用

侧栏目前只有「仓库同步」。左下角：主题（跟随系统 / 浅色 / 深色）、语言（中文 / English）、数据文件路径。

**模型**：页顶按目录分标签，一次只显示一个目录。检查、同步、筛选、勾选都只作用于**当前目录**。标题下一行是该目录概况（仓库数、已对齐、需处理、上次检查时间）。

| 操作 | 范围 |
|---|---|
| 检查更新 | 当前目录已启用的仓库；默认只读本地，下拉可选「同时拉取远端」 |
| 「同步 N 个」 | 当前目录需处理的仓库（失败 / 有改动 / 将切换 / 落后 / 未检查） |
| 「同步所选 N 个」 | 勾选的仓库 |
| 行内「检查 / 同步 / 重试」 | 这一行 |
| 搜索与状态筛选 | 只改显示和勾选范围，不改检查/同步的作用范围 |

**规则摘要**

- 列表分「需要注意」「已对齐」「未启用」；需注意在前，已对齐默认折叠。
- 有换分支、本地改动、预计失败或未检查时，同步前会列出对象和原因并确认；未检查过会先做一次本地检查。无风险时直接同步。
- 结束后留汇总卡（更新 / 已最新 / 跳过 / 失败），失败可重试。
- 点目标分支可搜索或手输新分支名；回车只填入输入框，点「保存」才写入清单。
- 停用后不参与检查/同步，目标分支仍保留，可在「未启用」里重新启用。
- 「从工作台移除」只删清单记录、不删磁盘仓库；须先停用。
- 检查、同步、改清单同时只进行一轮；进行中只禁用冲突操作，列表仍可滚动、筛选、复制路径。

## 命令行

在本目录用 `python3 -m workbench`，或使用安装后的 `rocky-workbench` 入口。`--db` 写在子命令前面，其余参数写在子命令后面。

| 命令 | 作用 |
|---|---|
| `python3 -m workbench status` | 查看已启用仓库相对目标分支的状态（默认会 `fetch`） |
| `python3 -m workbench status --no-fetch` | 不访问远端，只用本地 `origin` 记录 |
| `python3 -m workbench sync` | 切到目标分支并快进到 `origin/目标分支` |
| `python3 -m workbench serve` | 打开本机页面 |
| `python3 -m workbench doctor` | 只读检查环境与工作区 |
| `python3 -m workbench --db /path/to/workbench.db status` | 指定清单文件 |

```bash
python3 -m workbench status api-mall-v2
python3 -m workbench status --jobs 3          # 默认并发 6
python3 -m workbench sync api-mall-v2 vue-manage
```

**和页面的差别（易踩坑）**

- 命令行不带仓库名时：范围是清单里**全部已启用**仓库，**跨目录**。
- 页面检查/同步：只覆盖**当前目录标签**。
- 两边都只处理已启用的记录。清单的添加、改分支、启用/停用、移除都在页面完成；命令行没有对应子命令。

从别的目录运行：

```bash
python3 /path/to/rocky-workbench/workbench/__main__.py status
```

## 环境体检

`doctor` 是只读检查：工具链、必需环境变量（只查是否存在）、仓库状态、配置端口、磁盘空间、证书，以及可选的远端/gh 检查。它不会 checkout、fetch 或写入清单。

- 配置：整个项目一份 `data/rocky-workbench.toml`；多个目录用 `[[directory]]` 段描述。
- 命令行：`python3 -m workbench doctor`，支持 `--json`、`--network`、`--strict`。
- 页面：侧栏 **环境体检**。进入页面不会自动检查；点“开始检查”，结果缓存在本机。
- 详细方案：[environment-doctor-plan.md](https://github.com/linyu19872008/rocky-workbench/blob/main/docs/environment-doctor-plan.md)。

## 同步规则与安全

同步语义由 `workbench/repos/git.py` 实现，页面与命令行共用。

会停下来的情况：

- 工作区有未提交改动，或正在合并 / 变基 / 拣选 / 二分 → **跳过**，分支与工作区不动
- 远端没有清单里的分支 → **无此分支**
- 当前分支与远端分叉，快进失败 → 停在原提交
- 要切过去的本地分支已与远端分叉 → 留在原分支
- 目录不存在，或路径下没有 `.git` → **失败**

其他约定：

- `stay`：保持当前检出分支，只做快进；分离头指针会失败
- 快进成功后，若本地分支还没有上游，设为 `origin/目标分支`
- 普通 `git` 60 秒超时，fetch 180 秒。Git 非交互运行（`GIT_TERMINAL_PROMPT=0`、SSH `BatchMode=yes`），同步会发送开始/心跳事件，并支持取消。

`sync` 汇总分组：已是最新、已更新、已切换、已跳过、无此分支、失败。

## 清单与数据

默认清单位置取决于运行方式：

- 源码目录：`data/workbench.db`（已加入 `.gitignore`，含 `-wal` / `-shm`）
- 安装后的包：平台用户数据目录
  （macOS 为 `~/Library/Application Support/rocky-workbench/`，
  Linux 为 `$XDG_DATA_HOME/rocky-workbench/` 或 `~/.local/share/rocky-workbench/`，
  Windows 为 `%APPDATA%\rocky-workbench\`）

可用 `--db` 或环境变量 `ROCKY_WORKBENCH_DB` 覆盖。目录不存在会自动创建。每次打开数据库时，会自动应用 `workbench/migrations/` 下尚未执行的迁移（只向前，没有单独的 `migrate` 子命令）。

若根目录还留着旧的 `workbench.db`，且 `data/` 里还没有，启动时会移过去（不覆盖 `data/` 已有文件）。显式 `--db` 路径不会被移动。

| 表 | 内容 |
|---|---|
| `directories` | 代码所在目录，路径唯一 |
| `repos` | 目录、仓库名、目标分支、是否启用、顺序；同一目录下仓库名唯一 |
| `schema_migrations` | 已应用的迁移版本（由迁移器维护） |

改表结构请新增编号文件，例如 `workbench/migrations/002_….sql`。不要改已经发布过的迁移文件。

仓库路径是「目录 / 仓库名」。加入时该路径必须已存在且含 `.git`。

同一仓库名出现在多个目录且都启用时，命令行点名以及页面的刷新/同步会停下来提示。改分支、停用、启用、移除按记录 id，可分别处理。

## 退出码

主要针对 `sync`（`status` 在清单有效时为 0；某个远端暂不可达时写在该仓库说明里）。

| 退出码 | 含义 |
|---|---|
| 0 | 全部处理完。跳过有本地改动的仓库也算正常结束 |
| 1 | 至少一个仓库失败，或远端没有目标分支 |
| 2 | 清单写错，或点了清单里没有的仓库；`--jobs` 小于 1 也是 2 |

## 开发与维护

推到 `main` 或向 `main` 开 PR 时，GitHub Actions 会在 Ubuntu 上跑 Python 3.11–3.14、在 macOS/Windows 上跑 3.13，并执行 lint、仓库一致性检查和 wheel 安装冒烟测试。

```bash
python3 -m unittest discover -s tests
python3 -m pip install -r requirements-dev.txt
python3 -m build
```

**改什么去哪**

| 改动 | 位置 |
|---|---|
| 跳过 / 切换 / 快进语义 | `workbench/repos/git.py`，并补 `tests/test_git_safety.py` |
| HTTP 路由、静态资源、事件流 | `workbench/server.py` |
| 选仓、并发、页面载荷、选目录 | `workbench/repos/service.py` |
| SQLite 读写 | `workbench/repos/store.py` |
| Schema 迁移 | `workbench/migrations/*.sql`，执行器 `workbench/repos/migrate.py` |
| 环境体检 | `workbench/doctor/`，测试 `tests/test_doctor_*.py` |
| 校验、`stay`、默认 db / 旧文件迁移 | `workbench/repos/config_file.py` |
| CLI 参数、终端输出、退出码 | `workbench/cli.py` |
| 侧栏菜单 | `workbench/registry.py` |
| 壳层（菜单、主题、语言、加载页脚本） | `workbench/web/shell.js` |
| UI 多语言 | `workbench/web/i18n/` |
| 弹层等 UI 原语 | `workbench/web/ui.js` |
| 仓库同步页 | `workbench/web/pages/repos.js` |
| 样式 | `workbench/web/tokens.css`、`base.css`、`components.css` |

入口：`workbench/__main__.py` → `workbench.cli`。页面与命令行须保持同一套同步结果。

**加一个侧栏功能**

1. 在 `workbench/registry.py` 的 `MENUS` 加一项：`id`、`label`、`href`（`#/` + 同一 id）。
2. 新建 `workbench/web/pages/<id>.js`，导出 `window.workbenchPages.<id> = { mount, unmount }`。
3. 需要接口时在 `workbench/server.py` 加路由；与仓库同步无关的逻辑不要塞进 `workbench/repos/`。

`docs/ux-overhaul-plan.md` 是历史 UX 方案记录，不是现行规范。

行为说明有变更时，请同时更新 [README.md](https://github.com/linyu19872008/rocky-workbench/blob/main/README.md) 与本文。另见 [CONTRIBUTING.md](https://github.com/linyu19872008/rocky-workbench/blob/main/CONTRIBUTING.md)、[docs/release.md](https://github.com/linyu19872008/rocky-workbench/blob/main/docs/release.md) 与 [SECURITY.md](https://github.com/linyu19872008/rocky-workbench/blob/main/SECURITY.md)。

## 语言

- Web：`zh-CN` / `en`。未选择时跟 `navigator.language(s)`（`zh*` → 中文，否则英文）；选择后写入 `localStorage` 的 `workbench-locale`。
- 侧栏主题旁的地球图标可切换语言。
- CLI、HTTP JSON/SSE、服务端日志始终为英文；页面用稳定的 `kind` / `detail_code` 做多语言展示。

## 许可证

本项目采用 MIT 许可证，详见 [LICENSE](https://github.com/linyu19872008/rocky-workbench/blob/main/LICENSE)。
