# Environment Doctor 规划

> 状态：M1–M3 已实现，随 0.4.0 发布；本文保留规划与验收口径。
>
> 适用版本：0.4.0 起步。
>
> 修订：2026-12-01 — manifest 收敛为项目 `data/rocky-workbench.toml` 单文件；不读取任何仓库内同名文件。

## 阅读顺序

- 先看结论：第 2、5 节
- 看产品范围：第 3、4、7 节
- 看实现方案：第 6、8、9、10、11 节
- 看验收与排期：第 13–15 节
- 需要拍板：第 17 节

## 1. 背景

Rocky Workbench 现在解决的是“多仓本地工作区的分支同步”：

- 用 SQLite catalog 管理目录与仓库；
- 检查/切换/快进只走安全路径；
- CLI 与 Web UI 共享同一套同步语义。

但开发者真正开始工作前，还有一类问题不在同步范围内：

- 机器上有没有正确的 Python / Node / pnpm / git / docker / gh；
- 目录和仓库是否真的存在、是否 dirty、是否落后远端；
- 业务服务期望的端口有没有被占用；
- 必需的环境变量是否存在；
- 磁盘够不够、证书有没有过期；
- 远端/鉴权是否可达。

这些问题现在靠人肉排查。Doctor 的目标是把它们变成一份可执行、可复制、只读的体检报告。

## 2. 定位结论

**Doctor 不是完全独立的工具，也不是 sync 的子功能，而是同一工作区模型上的只读诊断层。**

它和仓库同步是兄弟关系：

- 共享 catalog 数据源；
- 共享 Git 状态语义；
- 共享并发/SSE/CLI 外壳；
- 不共享写路径：Doctor 只读，sync 是唯一会修改工作区的执行器；
- 互不调用：Doctor 不执行 sync，sync 不自动跑 Doctor。

```text
                 ┌─────────────────────────┐
                 │  catalog (SQLite)       │
                 │  directories / repos    │
                 └────────────┬────────────┘
                              │
                 ┌────────────▼────────────┐
                 │ read-only workspace     │
                 │ probe (status_one,      │
                 │ fetch=False)            │
                 └───────┬─────────┬───────┘
                         │         │
                 ┌───────▼───┐ ┌───▼────────┐
                 │  Doctor   │ │ Sync status│
                 │ (read)    │ │ (read)     │
                 └───────────┘ └────────────┘
                                      │
                              ┌───────▼────────┐
                              │ Sync executor  │
                              │ (mutating)     │
                              └────────────────┘
```

## 3. 目标与非目标

### 3.1 目标

1. 一条命令 / 一个页面回答：“当前机器 + catalog 能不能顺利开工？”
2. 60 秒内返回；超时返回部分结果，不挂死。
3. 每个失败项都有可复制的修复命令。
4. 只读：不改仓库、不安装工具、不写 catalog。
5. CLI 与 UI 结果一致，CLI 支持 `--json` 供脚本消费。
6. 零第三方运行时依赖，继续遵守标准库优先。
7. macOS/Linux 可用；Windows 明确标记未完整支持。

### 3.2 非目标

- 不自动安装工具、不自动改系统配置；
- 不自动 `docker compose up`、不启动/停止服务；
- 不切分支、不 fetch、不快进；
- 不读取/打印 `.env` 的值；
- 不扫描任意网段，只检查 manifest 声明的端口；
- V1 不做 Windows 进程归属；
- V1 不落库、不做历史趋势。

## 4. 用户场景

| 场景 | 现在 | Doctor 之后 |
|---|---|---|
| 新机器 onboarding | 逐个报错、问人 | 一次列全阻塞项和修复命令 |
| 早上开工 | 先 sync，再发现环境不对 | 先 doctor，再决定 sync |
| 接手中途项目 | 不知道缺哪个工具/端口 | manifest + doctor 给出清单 |
| 本地联调 | 手动 `lsof` / `tail -f` | 端口/日志可见（后续阶段） |
| push 前 | 等远端 CI 报错 | 后续 Preflight 扩展 |
| 同步失败后 | 看英文报错猜原因 | Doctor 用 stable code 解释 |

## 5. 与仓库同步的关系

### 5.1 共享什么

| 共享项 | 现有实现 | Doctor 用法 |
|---|---|---|
| 目录/仓库清单 | `workbench/repos/store.py` 的 `list_directories` / `list_repos` | 只读加载 |
| Git 状态语义 | `workbench/repos/git.py::status_one` | `fetch=False` 探测 |
| 批量状态 | `workbench/repos/service.py::collect_status` | `fetch=False` 复用 |
| 并发默认值 | `DEFAULT_JOBS = 6` | 控制 Doctor 并发 |
| SSE | `workbench/server.py::_stream` | 推送 Doctor 结果 |
| 菜单/页面 | `workbench/registry.py` + `web/pages/<id>.js` | Doctor 页面 |
| CLI 外壳 | `workbench/cli.py` | 新增 `doctor` 子命令 |

### 5.2 边界

- **只读 vs 写入**：Doctor 只允许 `git status`、`rev-parse`、`ls-remote`、`--version`、`docker info`、`openssl x509` 这类只读命令；sync 才允许 `fetch`、`checkout`、`merge --ff-only`。
- **不自动触发**：Doctor 不调用 `sync`；sync 也不在每次执行前跑 Doctor。两者都由用户显式触发。
- **网络语义不同**：Doctor 的远端检查用 `git ls-remote`（不更新 refs）；sync 的 `fetch=True` 会更新远端引用。输出必须标注“本地状态 / 已检查远端”。
- **结果模型分离**：Doctor 用 `CheckResult`（severity/fix），sync 用 `Outcome`（kind/detail_code）。中间用 adapter 映射，不强行共用一个 dataclass。
- **禁用仓库**：V1 只检查 enabled repos，与 sync 一致；以后可加 `--all`。
- **空 catalog**：全局检查照常执行；workspace 检查返回 `skip: catalog empty`，不报错。

### 5.3 防漂移规则

1. Doctor 的 repo 检查只允许调用 `collect_status(..., fetch=False)` / `status_one`，禁止另写 `git status` 解析。
2. `Outcome.kind` / `detail_code` → `CheckResult.severity` / `fix` 的映射集中在一个 adapter 中。
3. Doctor 不得调用任何 sync 的写函数（`sync_one`、`collect_sync`）。
4. Doctor 的远程检查不得调用 `fetch_branch`。

## 6. 配置：单一 `rocky-workbench.toml`

### 6.1 结论：V1 只允许一个文件

- **位置**：项目数据目录下的 `data/rocky-workbench.toml`（与 `data/workbench.db` 同级）。
- 源码运行：`<repo>/data/rocky-workbench.toml`；`data/` 已加入 `.gitignore`，不会污染仓库提交。
- 安装运行：没有项目 `data/`，使用用户数据目录下的 `rocky-workbench.toml`（与默认 catalog 同级）。
- **manifest 与 `--db` 解耦**：`--db` 只改 catalog 位置，manifest 仍取上述固定路径；只有 `--manifest` 可覆盖。
- **一个项目只有一份 manifest**；多个 catalog 目录通过 `[[directory]]` 段描述。
- **不读取任何仓库内的 `rocky-workbench.toml`**，也不向仓库写配置文件。
- `doctor --manifest <path>` 仅用于测试/高级覆盖；默认行为仍是项目 `data/` 单文件。
- V1 **不自动创建**该文件；缺失时输出 `WARN manifest` 并进入 auto-detect。
- `data/` 被清理或删除时 manifest 也会丢失；V1 需要用户自行备份。
- 使用标准库 `tomllib`，Python 3.11+ 可用。

### 6.2 示例

```toml
version = 1

[doctor]
required_tools = ["python>=3.11", "git", "node>=20", "pnpm", "docker", "gh"]
min_free_gb = 2
warn_free_gb = 3
network = false

[[directory]]
path = "/Users/linyu/code/rocky-repos"
required_env = ["DATABASE_URL"]
optional_env = ["SENTRY_DSN"]

[[directory.ports]]
name = "api"
host = "127.0.0.1"
port = 8000
required = true
health = "/healthz"

[[directory.ports]]
name = "web"
host = "127.0.0.1"
port = 3000
required = false

[[directory.certificates]]
path = "certs/localhost.pem"
warn_days = 30

[[directory]]
path = "/Users/linyu/code/other"
required_env = []
```

### 6.3 字段规则

**全局 `[doctor]`**：

| 字段 | 规则 |
|---|---|
| `required_tools` | `name` 或 `name>=x.y`；V1 只支持 `>=`，对所有目录生效 |
| `min_free_gb` | 低于硬阈值 FAIL |
| `warn_free_gb` | 低于该值 WARN；默认 `min_free_gb * 1.5` |
| `network` | 是否默认做远端检查；CLI `--network` 可覆盖 |

**每个 `[[directory]]`**：

| 字段 | 规则 |
|---|---|
| `path` | 必须与 catalog 中的目录匹配；建议绝对路径或 `~` 展开；相对路径按项目根目录解析，不按 `data/` 解析 |
| `required_env` | 只检查存在性，不打印值 |
| `optional_env` | 缺失为 WARN |
| `ports[].required` | 必需端口未监听为 FAIL，否则 WARN |
| `ports[].health` | 配置后做 HTTP 健康检查 |
| `certificates[].warn_days` | 证书剩余天数低于该值 WARN，过期 FAIL |

`[[directory.ports]]` 和 `[[directory.certificates]]` 归属于最近一个 `[[directory]]`，这是 TOML 的标准嵌套数组语义。

### 6.4 目录匹配与冲突

- `path` 先 `expanduser()` 再 `resolve()`，与 catalog 目录比较；
- 两个 `[[directory]]` 指向同一路径 → `FAIL manifest.directory.<dir>`（detail: duplicate）；
- manifest 中出现 catalog 里没有的目录 → `WARN manifest.directory.<dir>`（detail: unknown）；
- catalog 目录没有对应 `[[directory]]` 段 → 只使用全局 `[doctor]` 默认值，不报错；仍执行 auto-detect 的工具提示，但该目录不做 env/ports/certs 检查；
- 目录级路径（证书等）必须落在该目录内，禁止 `..` 逃逸。

### 6.5 Auto-detect

manifest 不存在时，按 catalog 目录逐个探测：

- `package.json` → 检查 node；
- `pnpm-lock.yaml` → 检查 pnpm；
- `pyproject.toml` / `requirements.txt` → 检查 python；
- `Dockerfile` / `compose.yml` / `compose.yaml` → 检查 docker；
- `.github/workflows/` → 可选提示 gh。

输出一条全局 `WARN manifest`：manifest 不存在，当前使用自动探测规则。自动探测只检查存在性，不检查版本下限，也不猜测 env/ports/certs。

### 6.6 解析与校验

- `version` 必须是 `1`；缺失或不是 1 → `FAIL manifest.version`；
- 顶层未知字段 → `WARN manifest`（detail: unknown_key），保持向前兼容；
- 类型错误、非法工具名、重复端口名 → `FAIL manifest.invalid`；
- manifest 解析失败时，全局检查继续，依赖 manifest 的检查降级为 `SKIP manifest.invalid`。

### 6.7 与 `data/` 的关系

- `data/workbench.db` 是 catalog，`data/rocky-workbench.toml` 是 Doctor 配置，二者同级；
- `data/` 已被 `.gitignore` 忽略，因此 V1 不会把配置写进任何代码仓库；
- 备份/迁移时这两个文件应一起复制；
- 删除 `data/` 会同时删除 catalog 和 manifest；Doctor 发现 manifest 缺失时只做 auto-detect，不会自动重建。

## 7. 检查项

| ID | 分类 | 检查 | 数据来源 | FAIL 条件 |
|---|---|---|---|---|
| `tool.<name>` | tools | 工具存在/版本 | `which` + `--version` | required 缺失或低于下限 |
| `env.<dir>.<key>` | environment | 环境变量存在 | `os.environ` | required 缺失 |
| `dir.<id>` | workspace | 目录存在/可读 | `list_directories` | 不存在/不可读 |
| `repo.<dir>.<name>.path` | workspace | repo 路径存在且是 git | `list_repos` | 缺失/非 git |
| `repo.<dir>.<name>.dirty` | workspace | 工作区脏 | `status_one(fetch=False)` | 不 FAIL，WARN |
| `repo.<dir>.<name>.branch` | workspace | 分支状态 | `status_one` | detached / 目标缺失 |
| `repo.<dir>.<name>.behind` | workspace | 是否落后远端 | 本地 `origin/*` | 不 FAIL，WARN |
| `repo.<dir>.<name>.remote` | network | 远端可达/鉴权 | `git ls-remote` | 鉴权失败 / 分支缺失 |
| `port.<dir>.<name>` | services | 端口监听/健康 | `socket` + 可选 `lsof`/`ss` | required 未监听/健康失败 |
| `disk.<device>` | disk | 按卷展示可用空间 | `os.stat().st_dev` + `shutil.disk_usage` | 低于硬阈值 |
| `cert.<dir>.<path>` | certificates | 证书有效期 | `openssl x509 -checkend` | 已过期 |
| `gh.auth` | network | gh 登录态 | `gh auth status` | 未登录 |
| `manifest` | config | 单一 manifest 解析 | `tomllib` | 语法错误 |
| `manifest.version` | config | manifest 版本 | `tomllib` | 缺失或不是 1 |
| `manifest.invalid` | config | 字段/类型/工具名/端口名 | manifest | 非法值 |
| `manifest.directory.<dir>` | config | 目录段匹配 | manifest + catalog | 重复路径 / 未知目录 |

`<dir>` 是 catalog 目录 id；对 manifest 中的未知目录，可用路径 slug 代替。`<name>` 是仓库或端口名。

磁盘检查按 `st_dev` 分组，同一文件系统只生成一条结果；展示 `free / total / percent`，PASS 时折叠为一条系统摘要，WARN/FAIL 才进入主列表。不展示受影响路径/路径计数，避免同一卷重复信息。

> V1 实现把 repo 的 path / dirty / branch / behind 汇总为一条 `repo.<dir>.<name>`，后续需要更细颗粒度时再拆分。

### 7.1 严重级别

| 级别 | 含义 | 示例 |
|---|---|---|
| `pass` | 通过 | 工具版本满足 |
| `warn` | 不阻塞，但建议处理 | dirty、可选 env 缺失、证书即将过期 |
| `fail` | 阻塞开工 | 必需工具缺失、必需端口未监听、目标分支缺失 |
| `skip` | 未执行，必须写原因 | 未开 `--network`、未安装 `openssl`、Windows 不支持进程归属 |

### 7.2 远端检查

- 默认 `network = false`，60 秒预算更可控；
- `--network` 或 manifest `network = true` 才执行；
- 每个 repo 用 `git ls-remote --exit-code origin <target>`，超时 5 秒；
- 鉴权失败、目标分支不存在 → FAIL；
- 网络超时 → WARN，并标注“可能是网络问题，不等于配置错误”；
- 输出中不打印带凭据的 remote URL。

### 7.3 端口检查

- 先用 `socket.connect` 判断是否可连接；
- 需要进程归属时，macOS 用 `lsof -nP -iTCP:<port> -sTCP:LISTEN`，Linux 用 `ss -ltnp`；
- 工具缺失时跳过进程归属，仍保留监听状态；
- 配置了 `health` 的端口会额外请求健康 URL，超时 2 秒；
- 端口被非预期进程占用时给 WARN，并展示 PID/命令（可用时）。

### 7.4 证书检查

- 通过 `openssl x509 -checkend <秒> -noout -in <path>` 判断；
- 未安装 `openssl` → SKIP，并给出安装建议；
- 不读取证书私钥；
- 路径必须在 catalog 目录内。

## 8. CLI 设计

```bash
rocky-workbench doctor
rocky-workbench doctor --json
rocky-workbench doctor --network
rocky-workbench doctor --strict
```

| 参数 | 含义 |
|---|---|
| `--json` | 输出稳定 JSON，供脚本/CI 消费 |
| `--network` | 增加远端与 gh 检查 |
| `--strict` | WARN 也视为失败 |
| `--directory <path>` | 只检查指定目录（后续可选） |
| `--manifest <path>` | 覆盖默认 manifest 路径，仅用于测试/高级用法 |

### 8.1 退出码

| 码 | 含义 |
|---|---|
| 0 | 没有 FAIL（允许 WARN / SKIP） |
| 1 | 至少一个 FAIL |
| 2 | Doctor 无法启动（catalog 打不开、CLI 参数非法等）；manifest 语法错误属于 `FAIL`，退出码仍是 1 |

### 8.2 JSON 结构

```json
{
  "schema_version": 1,
  "generated_at": "2026-12-01T07:00:00Z",
  "duration_ms": 8421,
  "summary": {"pass": 14, "warn": 3, "fail": 2, "skip": 1},
  "checks": [
    {
      "id": "tool.node",
      "category": "tools",
      "severity": "fail",
      "title": "Node.js",
      "detail": "not found on PATH",
      "fix": "brew install node",
      "duration_ms": 12
    }
  ]
}
```

## 9. Web / SSE / UI

- 菜单：`MENUS` 增加 `doctor`，页面 `workbench/web/pages/doctor.js`；
- 路由：`GET /api/doctor/stream?network=0`，通过现有 `_stream` 推送：
  - `start`：manifest 路径与是否存在；
  - `result`：单条 `CheckResult`；
  - `done`：summary + duration；
- `GET /api/doctor/manifest`：返回默认 manifest 路径与是否存在（不返回 env 值）；
- UI 采用**异常优先**：
  - 默认筛选“需要处理”；顶部计数 chip 同时是筛选器；
  - 异常用卡片展示 fix + 复制，支持“复制全部修复”；
  - 通过项折叠为工具网格、目录/仓库表格、紧凑行；
  - 跳过项一条说明，网络关闭时给“开启远端检查”动作；
  - manifest 缺失显示 onboarding 横幅 + 复制示例配置；
  - 不展示内部 check ID；不提供“一键修复”；
  - 支持搜索、移动端布局、`aria-live` 状态播报。
- **进入页面不自动检查**：
  - 首次进入为空状态 + “开始检查” CTA；
  - 结果保存在浏览器 `localStorage`（按 catalog `configPath` 隔离，schema 版本化）；
  - 10 分钟后标记“结果可能已过期”，24 小时后失效；
  - 网络开关与缓存条件不一致时标记“检查条件已变化”；
  - 重跑时保留上次结果，完成后再替换；失败时保留上次成功结果；
  - 检查中离开页面 abort，不写入半成品。

## 10. 架构与模块

```text
workbench/doctor/
  __init__.py
  models.py          # Severity, CheckResult, Report
  manifest.py        # tomllib 加载、校验、auto-detect
  runner.py          # 并发、超时、60s deadline、稳定排序
  checks/
    tools.py
    env.py
    ports.py
    repos.py
    disk.py
    certs.py
    network.py
```

### 10.1 复用清单

| 能力 | 复用 |
|---|---|
| 目录/仓库 | `workbench/repos/store.py` |
| Git 状态 | `workbench/repos/git.py::status_one(fetch=False)` |
| 批量状态 | `workbench/repos/service.py::collect_status` |
| git 子进程 | `workbench/repos/git.py::git` |
| 并发上限 | `workbench/repos/service.py::DEFAULT_JOBS` |
| SSE | `workbench/server.py::_stream` |
| 菜单/页面 | `workbench/registry.py` + `web/pages/` |

### 10.2 60 秒预算

- `deadline = monotonic() + 60`；
- 每个检查取 `min(per_check_timeout, remaining)`；
- 工具版本检查 5s，端口连接 1–2s，远端 5s；
- 超时返回 `skip`/`fail`，不阻塞其他检查；
- 单个 `ThreadPoolExecutor`，避免仓库状态检查里再嵌套线程池；
- 输出按固定 category + id 排序，不依赖完成顺序。

## 11. 安全与脱敏

- 子进程固定 argv，`shell=False`，关闭 stdin；
- 工具名/版本要求只允许 `[a-zA-Z0-9._+-]`；
- 路径 resolve 后必须落在 catalog 目录内；
- 环境变量只输出存在/缺失，永不输出值；
- remote URL 输出前 redact；
- 不调用 `docker run` / `compose up` / `git fetch`；
- `openssl` / `lsof` 缺失时 SKIP，不自动安装；
- Doctor 只读，不新增写接口；后续执行类功能另做 CSRF/Origin 加固。

## 12. 数据模型

V1 不需要新表：

- 配置来自**单一** `data/rocky-workbench.toml`（安装模式为用户数据目录；可用 `--manifest` 覆盖）；
- 目录/仓库来自现有 `directories` / `repos`；
- 结果按需返回，不落库。

后续若要历史趋势，再新增 append-only migration：

- `doctor_runs`：时间、耗时、summary、catalog 版本；
- `doctor_findings`：run_id、check_id、severity、detail。

## 13. 测试计划

| 类型 | 用例 |
|---|---|
| 单元 | 单文件 manifest：多 `[[directory]]`、重复/未知目录、version 错误、字段非法、路径逃逸 |
| 单元 | 仓库内存在 `rocky-workbench.toml` 时必须被忽略（防侵入回归） |
| 单元 | manifest 固定在 `data/`，`--db` 改到别处时 manifest 路径不跟随（除 `--manifest` 覆盖） |
| 单元 | 版本 spec、severity/exit code、env 脱敏 |
| 单元 | 端口占用（本地 bind socket）、磁盘同卷去重/阈值、证书解析（临时自签证书） |
| 集成 | 临时 catalog + 临时 git repo：dirty、behind、missing branch、非 git 目录 |
| 集成 | `PATH` shim 模拟工具缺失/版本过低 |
| CLI | 人类输出、`--json` schema、退出码 0/1/2、`--strict` |
| Web | SSE start/result/done 顺序、页面注册、菜单校验 |
| 安全 | 输出不含 env 值、token、带凭据的 remote URL |
| 性能 | 20 个本地 repo、无网络，Doctor < 60s |
| 兼容 | Python 3.11–3.14；macOS/Linux；Windows 标记未支持 |

## 14. 验收标准

- 新机器缺 node/git/docker：60 秒内给出 FAIL + 修复命令，exit 1；
- 健康环境：exit 0，无 FAIL，WARN 有原因；
- `--json` 字段稳定，含 `schema_version`；
- UI 与 CLI 结果一致；
- 全程无写操作：不改 repo、不装工具、不写 catalog；
- 输出无 secrets；
- 只有一个 manifest 文件，位于项目 `data/rocky-workbench.toml`（安装模式为用户数据目录）；仓库内同名文件不被读取；
- 无 manifest 时 auto-detect 仍能给出基础结论；
- 新增页面通过 `scripts/ci_checks.py` 的菜单→页面校验。

## 15. 里程碑

| 阶段 | 内容 | 估算 |
|---|---|---|
| M1 | models + manifest + runner + tools/env/disk + CLI + 单测 | S/M |
| M2 | repo/port/cert/network + JSON + 集成测试 | M |
| M3 | SSE + Doctor 页面 + 菜单注册 + Web 测试 | M |
| M4 | 文档、示例 manifest、验收脚本 | S |

整体约 1–2 周（单人）；端口/证书的跨平台细节是主要不确定项。

## 16. 风险

| 风险 | 影响 | 应对 |
|---|---|---|
| 端口/进程解析跨平台 | Linux/macOS 输出不同 | 先 socket 连接，再可选 lsof/ss；Windows 跳过 |
| 证书依赖 openssl | 无 openssl 环境无法检查 | SKIP + 安装建议 |
| 远端检查慢 | 超过 60s | 默认关闭网络；5s 超时；并发上限 |
| manifest 缺失 | 只能 auto-detect | WARN + 示例配置 |
| 单文件不随仓库分发 | `data/` 被 gitignore，团队/新机器需要手工复制 | V1 接受；后续提供导出/导入或模板 |
| 单文件多目录配置可能变长 | 可读性下降 | 每个 `[[directory]]` 保持短小；后续拆分需评审 |
| 与 sync 语义漂移 | 两边结论不一致 | 复用 `status_one(fetch=False)`，禁止重写 |
| 输出泄漏 secrets | 安全事故 | 只报存在性；redact 测试 |
| 误报导致信任下降 | 用户忽略 Doctor | 严格区分 required/optional；WARN 不阻塞 |

## 17. 已定与待拍板

已定：manifest 采用项目 `data/rocky-workbench.toml` 单文件；安装模式使用用户数据目录；不读取任何仓库内同名文件；`--manifest` 仅测试/高级覆盖。

| 决策 | 建议 |
|---|---|
| 默认是否联网 | 默认关闭，`--network` 开启 |
| required 端口未监听 | FAIL |
| 证书检查是否接受 openssl 依赖 | 接受，缺失 SKIP |
| V1 是否支持 Windows | 否，明确标注 |
| 是否保存历史 | V1 不保存 |

## 18. 不做清单

- 网页终端 / 任意命令执行；
- 自动安装工具 / 自动改系统配置；
- 自动 sync / 自动切分支；
- 读取 `.env` 内容；
- 每个仓库一份 manifest，或向仓库写配置；
- Kubernetes / SSH / 云控制台；
- 容器启动/停止；
- Windows 进程归属（V1）。
