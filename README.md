<div align="center">
  <img src="workbench/web/icon.png" alt="Rocky Workbench" width="120">
  <h1>Rocky Workbench</h1>
  <p>
    <a href="https://github.com/linyu19872008/rocky-workbench/actions/workflows/ci.yml"><img src="https://github.com/linyu19872008/rocky-workbench/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  </p>
</div>

本机用的工作台（仓库名 `rocky-workbench`）。目前只有「仓库同步」：按清单把启用的仓库切到各自的目标分支，并且只做快进。页面和命令行读写同一份 SQLite 清单。

命令入口仍是 Python 包 `workbench`：`python3 -m workbench …`。

清单里没有的目录不会被切换，也不会被拉取。同步只用 `fetch`、`checkout` 和 `merge --ff-only`。单条 `git` 超过 180 秒记为失败；`GIT_TERMINAL_PROMPT=0`，账号询问不会弹出。

## 环境

- Python 3.10+，只用标准库
- 本机已安装 `git`，远端名为 `origin`
- 页面上的「选择目录」通过 macOS 的 `osascript` 打开文件夹窗口

服务只接受 `127.0.0.1`、`localhost`、`::1`。推到 `main` 或向 `main` 开 PR 时，GitHub Actions 会在 Python 3.10 / 3.11 / 3.12 上跑同一套 `unittest`。

## 第一次使用

在本目录执行：

```bash
python3 -m workbench serve
```

浏览器打开 http://127.0.0.1:8765/ 。终端会打印实际地址；换端口用 `python3 -m workbench serve --port 8766`。按 Ctrl+C 停止。

第一次打开时清单是空的：

1. 点「新增」，在右侧面板里选择目录。可以用「选择目录…」打开系统文件夹窗口，也可以直接填写路径。
2. 在同一个面板里选项目、设置目标分支（「保持当前」或「指定分支」），决定是否启用，然后点「添加仓库」。
3. 点「检查更新」。默认只检查本地已有的 `origin/*`，不访问远端；需要连远端时点旁边的下拉，选「同时拉取远端」。标题下方的状态行会显示上次检查时间。

目标分支的候选项来自本地分支和已有的 `origin/*`，这一步不访问远端。也可以手写分支名。「保持当前」会把目标写成 `stay`。

## 页面

侧栏目前是「仓库同步」。左下角两个按钮分别是主题（跟随系统 / 浅色 / 深色）和数据文件路径。

页面按目录分组：页顶的目录标签一次只显示一个目录，检查、同步、筛选和选择都作用在当前目录上。

标题下面一行是当前目录的概况：多少仓库、多少已对齐、多少需处理、上次检查时间。

| 操作 | 范围 |
|---|---|
| 检查更新 | 当前目录里已启用的仓库，默认只读本地；下拉里可以选「同时拉取远端」 |
| 「同步 N 个」 | 当前目录里需要处理的仓库（失败 / 有改动 / 将切换 / 落后 / 未检查） |
| 勾选后点「同步所选 N 个」 | 勾选的仓库 |
| 某一行的「检查 / 同步 / 重试」 | 这一行 |
| 搜索和「全部 / 需处理 / 失败 / 有改动 / 将切换 / 落后」 | 只改变显示和选择范围，不改变检查/同步的范围 |

列表分「需要注意」「已对齐」「未启用」三组。需要注意的排在前面；已对齐默认折叠，可以展开。

有仓库要换分支、有本地改动、预计失败或还没检查时，同步前会先列出全部作用对象和原因，确认后才开始；还没检查过的话，会先做一次本地检查再弹确认。没有这些情况时直接同步。

检查或同步结束后，列表上方会留一张汇总卡：更新、已最新、跳过、失败各多少个，失败项可以重试。

点目标分支可以搜索后修改，也可以直接输入清单里还没有的分支名。回车只把高亮项填进输入框，点「保存」才写入清单。停用后不再参与检查和同步，目标分支还留着，在当前目录的「未启用」里重新启用。未启用行的「…」里可以「从工作台移除」：只删清单记录，不删磁盘上的仓库，目标分支也不再保留。已启用的仓库要先停用。

检查、同步和改清单同时只进行一轮。进行中只禁用会冲突的操作，列表仍可滚动、筛选和复制路径。

## 命令行

在本目录执行。`--db` 写在子命令前面，其余参数写在子命令后面。

```bash
python3 -m workbench status                      # 全部已启用的仓库
python3 -m workbench status api-mall-v2          # 只看点名的仓库
python3 -m workbench status --no-fetch           # 不访问远端，只用本地已有的 origin 记录
python3 -m workbench status --jobs 3             # 同时访问远端的数量，默认 6

python3 -m workbench sync                        # 同步全部已启用的仓库
python3 -m workbench sync api-mall-v2 vue-manage
python3 -m workbench sync --jobs 3

python3 -m workbench --db /path/to/workbench.db status
```

`status` 不切换分支，也不合并。默认会 `fetch`，用来判断领先还是落后。输出按清单顺序，同一目标分支连在一起时合成一块。

`sync` 对每个选中的仓库做三件事：拉取目标分支、必要时切过去、再快进到 `origin/目标分支`。

命令行不带仓库名时，范围是清单里全部已启用的仓库，跨目录。页面上的刷新和同步只覆盖当前目录标签。两边都只处理已启用的记录。

从别的目录运行时，直接写入口文件的路径即可，例如：

```bash
python3 /path/to/rocky-workbench/workbench/__main__.py status
```

清单的添加、改目标分支、启用、停用和移除都在页面上完成。移除只针对已停用的记录。命令行没有对应子命令。

## 清单

默认文件是 `data/workbench.db`，已加入 `.gitignore`（含 `-wal`、`-shm`）。目录不存在时会自动创建，第一次读写时自动建表。根目录如果还留着旧的 `workbench.db`，且 `data/` 里还没有这份文件，启动时会把旧文件移过去，不会覆盖 `data/` 里已有的清单。指定了 `--db` 的其他路径不会被移动。

两张表：

| 表 | 内容 |
|---|---|
| `directories` | 代码所在目录，路径唯一 |
| `repos` | 目录、仓库名、目标分支、是否启用、顺序。同一目录下仓库名唯一 |

仓库路径是「目录 / 仓库名」。加入时这个路径必须已存在，且里面有 `.git`。

`stay` 表示保持当前检出的分支，只做快进。当前如果是分离头指针，这个仓库会失败。

同一个仓库名出现在多个目录里、并且都启用时，命令行点名以及页面上的刷新和同步都会停下来，提示它出现在多个目录里。改目标分支、停用、启用和移除按记录 id，可以分别处理。

## 同步时会停下来的情况

- 工作区有未提交改动，或正在合并、变基、拣选、二分：记为已跳过，分支和工作区保持原样。
- 远端没有清单里的分支：记为无此分支。
- 当前分支和远端分叉：快进失败，停在原提交。
- 要切过去的本地分支已经和远端分叉：留在原分支。
- 目录不存在，或路径下没有 `.git`：记为失败。

快进成功后，如果本地分支还没有上游，会把上游设为 `origin/目标分支`。

## 结果和退出码

`sync` 结束时按结果分组汇总：已是最新、已更新、已切换、已跳过、无此分支、失败。

| 退出码 | 含义 |
|---|---|
| 0 | 全部处理完。跳过有本地改动的仓库也算正常结束 |
| 1 | 至少有一个仓库失败，或远端没有目标分支 |
| 2 | 清单写错，或点了清单里没有的仓库。`--jobs` 小于 1 也是 2 |

`status` 在清单有效时退出码为 0。某个远端暂时访问不到时，写在该仓库的说明里。

## 改代码时看哪里

```
workbench/__main__.py       命令入口。把项目根加入 sys.path，再调用 workbench.cli
workbench/cli.py            参数、终端输出、退出码
workbench/server.py         本机 HTTP：静态文件、JSON、刷新和同步的事件流
workbench/registry.py       侧栏菜单
workbench/repos/store.py    SQLite 读写和建表
workbench/repos/config_file.py
                            仓库名、分支名校验，以及 stay
workbench/repos/service.py  按名字选择仓库、并发、页面载荷、选择目录
workbench/repos/git.py      工作区检查、fetch、checkout、快进
workbench/web/index.html    页面外壳（图标 sprite、favicon、样式入口）
workbench/web/tokens.css    颜色、字号、间距、圆角、动效变量（深/浅两套）
workbench/web/base.css      重置、应用外壳、侧栏
workbench/web/components.css
                            按钮、列表、弹层、表单、响应式
workbench/web/ui.js         界面原语：弹窗、气泡、菜单、提示、焦点陷阱
workbench/web/shell.js      菜单、主题、数据文件、页面脚本加载
workbench/web/pages/repos.js
                            仓库同步页
workbench/web/icon.png      图标
tests/                      清单、并发、页面接口、快进安全
```

页面和命令行要保持同一套同步结果。改跳过条件、切换条件或快进方式时，改 `workbench/repos/git.py`，并在 `tests/test_git_safety.py` 补上对应情况。

加一个侧栏功能：

1. 在 `workbench/registry.py` 的 `MENUS` 加一项：`id`、`label`、`href`（`#/` 加上同一个 id）。
2. 新建 `workbench/web/pages/<id>.js`，结束时写上 `window.workbenchPages.<id> = { mount, unmount }`。`shell.js` 会按菜单 id 加载这个脚本。
3. 需要接口时在 `workbench/server.py` 加路由。和仓库同步无关的逻辑不要塞进 `workbench/repos/`。

跑测试：

```bash
python3 -m unittest discover -s tests
```
