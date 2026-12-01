/* 仓库同步页：分组列表、检查/同步回执、新增抽屉、分支编辑、键盘与无障碍。 */
(function () {
  "use strict";

  const UI = window.workbenchUI;
  const esc = UI.esc;
  const icon = UI.icon;

  const FILTERS = [
    ["all", "全部"],
    ["attention", "需处理"],
    ["failed", "失败"],
    ["dirty", "有改动"],
    ["switching", "将切换"],
    ["behind", "落后"],
  ];

  const LAST_CHECK_KEY = "workbench-last-check";
  const GROUP_LABEL = { attention: "需要注意", aligned: "已对齐" };
  const ATTENTION_RANK = { failed: 0, missing: 0, dirty: 1, switching: 2, behind: 3, pending: 4 };

  const S = {
    directories: [],
    repos: [],
    paused: [],
    directoryId: 0,
    filter: "all",
    query: "",
    selected: new Set(),
    loaded: false,
    loading: true,
    error: "",
    busy: false,
    run: null,
    summary: null,
    lastChecked: {},
    collapsed: { aligned: null, paused: false },
    generation: 0,
    controller: null,
    runTimer: null,
    relTimer: null,
    editPopover: null,
    menuPopover: null,
    sheet: null,
    sheetModal: null,
    searchTimer: null,
    lastFailed: [],
  };

  let root = null;
  let els = {};
  let liveTimer = null;

  /* ---------- 挂载 ---------- */

  function mount(node) {
    root = node;
    S.summary = null;
    S.run = null;
    S.busy = false;
    S.error = "";
    S.loading = true;
    root.innerHTML = shellHTML();
    els = {
      main: root,
      statusLine: root.querySelector("#status-line"),
      checkBtn: root.querySelector("#check-btn"),
      checkToggle: root.querySelector("#check-toggle"),
      addBtn: root.querySelector("#add-btn"),
      syncBtn: root.querySelector("#sync-btn"),
      tabs: root.querySelector("#dir-tabs"),
      toolbar: root.querySelector(".toolbar"),
      search: root.querySelector("#search"),
      filters: root.querySelector("#filters"),
      runBar: root.querySelector("#run-bar"),
      runLabel: root.querySelector("#run-label"),
      progress: root.querySelector("#progress"),
      progressFill: root.querySelector("#progress-fill"),
      stopBtn: root.querySelector("#stop-btn"),
      scroll: root.querySelector("#panel-scroll"),
      selectionBar: root.querySelector("#selection-bar"),
      selectionCount: root.querySelector("#selected-count"),
      selectionSync: root.querySelector("#selection-sync"),
      selectionClear: root.querySelector("#selection-clear"),
    };
    els.checkToggle.innerHTML = icon("chevron-down");
    bind();
    S.lastChecked = readLastChecked();
    S.relTimer = window.setInterval(() => {
      if (!S.busy) renderStatusLine();
    }, 30000);
    load();
  }

  function unmount() {
    if (S.controller) S.controller.abort();
    if (S.runTimer) window.clearInterval(S.runTimer);
    if (S.relTimer) window.clearInterval(S.relTimer);
    if (S.searchTimer) window.clearTimeout(S.searchTimer);
    if (liveTimer) window.clearTimeout(liveTimer);
    closeBranchEditor();
    if (S.menuPopover) S.menuPopover.close();
    if (S.sheetModal) S.sheetModal.close();
  }

  function shellHTML() {
    return `
      <section class="panel" aria-labelledby="page-title">
        <header class="panel-head">
          <div class="head-row">
            <div class="head-title">
              <h1 id="page-title">仓库同步</h1>
              <p class="status-line" id="status-line">正在加载清单…</p>
            </div>
            <div class="head-actions">
              <div class="split-btn">
                <button type="button" class="btn ghost split-main" id="check-btn">
                  <span class="btn-label">检查更新</span>
                </button>
                <button type="button" class="btn ghost split-toggle" id="check-toggle" aria-label="选择检查方式" aria-haspopup="menu"></button>
              </div>
              <button type="button" class="btn ghost" id="add-btn" aria-label="新增仓库" title="新增仓库">${icon("plus")}<span class="btn-label">新增</span></button>
              <button type="button" class="btn primary" id="sync-btn">同步</button>
            </div>
          </div>
          <div class="toolbar">
            <div class="dir-tabs" id="dir-tabs" role="tablist" aria-label="代码目录"></div>
            <label class="search">
              ${icon("search", "search-icon")}
              <input id="search" type="search" placeholder="搜索仓库或分支" aria-label="搜索仓库或分支" autocomplete="off" spellcheck="false">
            </label>
          </div>
          <div class="filters" id="filters" role="group" aria-label="按状态筛选"></div>
          <div class="run-bar" id="run-bar" hidden>
            <span class="run-state"><span class="spinner" aria-hidden="true"></span><span id="run-label">正在处理…</span></span>
            <div class="progress" id="progress" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0" aria-label="操作进度"><div class="progress-fill" id="progress-fill"></div></div>
            <button type="button" class="btn quiet small" id="stop-btn" title="停止等待本页的进度；后台操作可能仍在进行">停止等待</button>
          </div>
        </header>
        <div class="panel-scroll" id="panel-scroll" tabindex="-1"></div>
        <footer class="selection-bar" id="selection-bar" hidden>
          <p class="selection-text">已选 <b id="selected-count">0</b> 个仓库</p>
          <div class="selection-actions">
            <button type="button" class="btn quiet small" id="selection-clear">清除选择</button>
            <button type="button" class="btn primary small" id="selection-sync">同步所选</button>
          </div>
        </footer>
      </section>
    `;
  }

  /* ---------- 绑定事件 ---------- */

  function bind() {
    els.checkBtn.addEventListener("click", () => runStatus(currentRows().map((row) => row.name), { fetchRemote: false }));
    els.checkToggle.addEventListener("click", () => {
      const names = currentRows().map((row) => row.name);
      UI.menu({
        anchor: els.checkToggle,
        label: "检查方式",
        items: [
          { label: "仅检查本地（不访问网络）", icon: "check", onClick: () => runStatus(names, { fetchRemote: false }) },
          { label: "同时拉取远端（会访问网络）", icon: "sync", onClick: () => runStatus(names, { fetchRemote: true }) },
        ],
      });
    });
    els.addBtn.addEventListener("click", () => openSheet());
    els.syncBtn.addEventListener("click", onSyncClick);
    els.stopBtn.addEventListener("click", stopWaiting);
    els.tabs.addEventListener("click", onTabClick);
    els.filters.addEventListener("click", onFilterClick);
    els.scroll.addEventListener("click", onContentClick);
    els.scroll.addEventListener("change", onContentChange);
    els.search.addEventListener("input", onSearchInput);
    els.selectionClear.addEventListener("click", clearSelection);
    els.selectionSync.addEventListener("click", () => {
      const names = selectedNames();
      if (names.length) askSync(names);
    });
  }

  /* ---------- 数据 ---------- */

  async function load() {
    S.loading = true;
    S.error = "";
    renderAll();
    try {
      const response = await fetch("/api/repos");
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.message || "清单无法读取");
      applyCatalog(data);
      S.loaded = true;
    } catch (error) {
      S.error = error.message || "清单无法读取";
    } finally {
      S.loading = false;
      renderAll();
    }
  }

  function applyCatalog(data) {
    const previous = new Map(S.repos.map((row) => [row.id, row]));
    S.directories = data.directories || [];
    S.paused = data.paused || [];
    S.repos = (data.repos || []).map((row) => {
      const old = previous.get(row.id);
      if (!old) return row;
      if (old.branch !== row.branch) {
        return Object.assign({}, row, {
          current: old.current,
          detail: "未刷新",
          kind: "pending",
          switching: false,
          behind: false,
          dirty: false,
          failed: false,
        });
      }
      return Object.assign({}, old, {
        directoryId: row.directoryId,
        directory: row.directory,
        order: row.order,
        branch: row.branch,
        target: row.target,
      });
    });
    S.repos.sort((a, b) => a.order - b.order);
    const names = new Set(S.repos.map((row) => row.name));
    for (const name of Array.from(S.selected)) {
      if (!names.has(name)) S.selected.delete(name);
    }
    ensureDirectory();
  }

  function mergeRow(row) {
    const index = S.repos.findIndex((item) => item.id === row.id);
    if (index === -1) S.repos.push(row);
    else S.repos[index] = Object.assign({}, S.repos[index], row);
    S.repos.sort((a, b) => a.order - b.order);
  }

  function mergeResponse(data) {
    if (data && data.row) mergeRow(data.row);
    else if (data && (data.directories || data.repos || data.paused)) applyCatalog(data);
    return data;
  }

  async function requestJSON(url, options) {
    const response = await fetch(url, options);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.message || "请求没有完成");
    return data;
  }

  function ensureDirectory() {
    const ids = S.directories.map((item) => item.id);
    if (ids.includes(S.directoryId)) return;
    let saved = 0;
    try { saved = Number(localStorage.getItem("workbench-directory")); } catch (error) { saved = 0; }
    S.directoryId = ids.includes(saved) ? saved : ids[0] || 0;
  }

  function rememberDirectory(id) {
    S.directoryId = id;
    try { localStorage.setItem("workbench-directory", String(id)); } catch (error) {}
  }

  function readLastChecked() {
    try { return JSON.parse(sessionStorage.getItem(LAST_CHECK_KEY) || "{}"); } catch (error) { return {}; }
  }

  function writeLastChecked() {
    try { sessionStorage.setItem(LAST_CHECK_KEY, JSON.stringify(S.lastChecked)); } catch (error) {}
  }

  /* ---------- 查询辅助 ---------- */

  function currentRows() {
    return S.repos.filter((row) => row.directoryId === S.directoryId);
  }

  function pausedRows() {
    return S.paused.filter((row) => row.directoryId === S.directoryId);
  }

  function repoByName(name) {
    return S.repos.find((row) => row.name === name);
  }

  function repoById(id) {
    return S.repos.find((row) => row.id === id);
  }

  function isPending(row) {
    return row.detail === "未刷新" || row.kind === "pending";
  }

  function isUpToDate(row) {
    return row.detail === "已是最新" || row.detail === "一致";
  }

  function needsAttention(row) {
    return Boolean(row.failed || row.dirty || row.switching || row.behind || isPending(row));
  }

  function needsConfirm(rows) {
    return rows.some((row) => row.failed || row.dirty || row.switching || isPending(row));
  }

  function matchesQuery(row) {
    if (!S.query) return true;
    const needle = S.query.toLowerCase();
    return row.name.toLowerCase().includes(needle) || String(row.target || row.branch || "").toLowerCase().includes(needle);
  }

  function matchesFilter(row) {
    if (S.filter === "all") return true;
    if (S.filter === "attention") return needsAttention(row);
    if (S.filter === "failed") return Boolean(row.failed);
    if (S.filter === "dirty") return Boolean(row.dirty);
    if (S.filter === "switching") return Boolean(row.switching);
    if (S.filter === "behind") return Boolean(row.behind);
    return true;
  }

  function selectedNames() {
    const names = new Set(currentRows().map((row) => row.name));
    return Array.from(S.selected).filter((name) => names.has(name));
  }

  function directoryName(directory) {
    const parts = String(directory.path || "").split("/").filter(Boolean);
    return parts.length ? parts[parts.length - 1] : directory.path;
  }

  function tabLabel(directory) {
    const parts = String(directory.path || "").split("/").filter(Boolean);
    const base = parts.length ? parts[parts.length - 1] : directory.path;
    const shared = S.directories.filter((item) => directoryName(item) === base);
    if (shared.length < 2 || parts.length < 2) return base;
    return parts.slice(-2).join("/");
  }

  function branchLabel(row) {
    return row.target || row.branch || "—";
  }

  function humanDetail(row) {
    const detail = String(row.detail || "").trim();
    if (!detail || detail === "未刷新") return "未检查";
    if (detail === "一致" || detail === "已是最新") return "已最新";
    return detail
      .replace(/有 (\d+) 处本地改动，同步会跳过/, "有 $1 处未提交改动 · 会跳过")
      .replace(/分叉：领先 (\d+)，落后 (\d+)/, "已分叉 · 领先 $1 / 落后 $2");
  }

  function statusOf(row) {
    if (row._running) {
      return { tone: "accent", icon: "spinner", text: (S.run && S.run.verb) || "处理中" };
    }
    if (row.failed) {
      return { tone: "danger", icon: "alert", text: humanDetail(row), title: row.detail };
    }
    if (isPending(row)) {
      return { tone: "muted", icon: "dot", text: "未检查" };
    }
    if (row.dirty) {
      return { tone: "warn", icon: "dot", text: humanDetail(row), title: row.detail };
    }
    if (row.switching) {
      const diff = row.current && row.current !== branchLabel(row) ? "（当前 " + row.current + "）" : "";
      return { tone: "accent", icon: "arrow-right", text: "将切到 " + branchLabel(row) + diff };
    }
    if (row.behind) {
      return { tone: "warn", icon: "arrow-down", text: humanDetail(row) };
    }
    if (isUpToDate(row)) {
      return { tone: "success", icon: "check", text: "已最新" };
    }
    return { tone: "muted", icon: "dot", text: humanDetail(row) };
  }

  function statusHTML(row) {
    const status = statusOf(row);
    const mark = status.icon === "spinner"
      ? '<span class="spinner small" aria-hidden="true"></span>'
      : status.icon === "dot"
        ? '<span class="status-dot" aria-hidden="true"></span>'
        : '<span class="status-glyph" aria-hidden="true">' + icon(status.icon) + "</span>";
    const title = status.title ? ' title="' + esc(status.title) + '"' : "";
    return '<span class="status tone-' + status.tone + '"' + title + ">" + mark + '<span class="status-text">' + esc(status.text) + "</span></span>";
  }

  function primaryAction(row) {
    if (row._running) return "";
    let action = null;
    if (isPending(row)) action = { label: "检查", attr: "data-check-one" };
    else if (row.failed) action = { label: "重试", attr: "data-retry" };
    else if (row.behind || row.switching) action = { label: "同步", attr: "data-sync" };
    if (!action) return "";
    return '<button type="button" class="btn quiet small row-primary" ' + action.attr + '="' + esc(row.name) + '"' + (S.busy ? " disabled" : "") + ">" + action.label + "</button>";
  }

  function rowHTML(row) {
    const selected = S.selected.has(row.name);
    return (
      '<tr class="repo-row' + (selected ? " is-selected" : "") + '" data-id="' + row.id + '" data-name="' + esc(row.name) + '">' +
        '<td class="cell-check"><label class="check-hit"><input type="checkbox" class="row-check" data-check="' + esc(row.name) + '"' + (selected ? " checked" : "") + ' aria-label="选择 ' + esc(row.name) + '"></label></td>' +
        '<td class="cell-name"><span class="repo-name" title="' + esc((row.directory || "") + "/" + row.name) + '">' + esc(row.name) + "</span>" +
          '<button type="button" class="branch-chip" data-edit="' + row.id + '" title="目标分支 ' + esc(branchLabel(row)) + '，点击修改">' + esc(branchLabel(row)) + "</button></td>" +
        '<td class="cell-status">' + statusHTML(row) + "</td>" +
        '<td class="cell-actions"><span class="row-actions">' + primaryAction(row) +
          '<button type="button" class="icon-btn row-menu-btn" data-menu="' + row.id + '" aria-label="' + esc(row.name) + ' 的更多操作" aria-haspopup="menu">' + icon("more") + "</button></span></td>" +
      "</tr>"
    );
  }

  function pausedRowHTML(row) {
    return (
      '<tr class="repo-row paused-row" data-id="' + row.id + '" data-name="' + esc(row.name) + '">' +
        "<td class=\"cell-check\"></td>" +
        '<td class="cell-name"><span class="repo-name">' + esc(row.name) + '</span><span class="branch-chip static" title="目标分支 ' + esc(branchLabel(row)) + '">' + esc(branchLabel(row)) + "</span></td>" +
        '<td class="cell-status"><span class="status tone-muted"><span class="status-glyph" aria-hidden="true">' + icon("ban") + '</span><span class="status-text">已停用 · 不参与检查</span></span></td>' +
        '<td class="cell-actions"><span class="row-actions"><button type="button" class="btn quiet small" data-restore="' + row.id + '"' + (S.busy ? " disabled" : "") + '>启用</button>' +
        '<button type="button" class="icon-btn row-menu-btn" data-menu-paused="' + row.id + '" aria-label="' + esc(row.name) + ' 的更多操作" aria-haspopup="menu">' + icon("more") + "</button></span></td>" +
      "</tr>"
    );
  }

  /* ---------- 渲染 ---------- */

  function renderAll() {
    renderStatusLine();
    renderHeadButtons();
    renderTabs();
    renderFilters();
    renderSelection();
    renderContent();
  }

  function renderStatusLine() {
    if (!els.statusLine) return;
    let html = "";
    if (S.loading && !S.loaded) {
      html = "正在加载清单…";
    } else if (S.error) {
      html = '<span class="tone-danger">清单读取失败</span>';
    } else if (!S.directories.length) {
      html = "还没有添加代码目录";
    } else {
      const rows = currentRows();
      const total = rows.length;
      if (!total) {
        els.statusLine.innerHTML = '<span class="stat-inline tone-muted">这个目录还没有启用的仓库</span>';
        return;
      }
      const attention = rows.filter(needsAttention).length;
      const aligned = total - attention;
      const pending = rows.filter(isPending).length;
      const checked = S.lastChecked[S.directoryId];
      const parts = ['<span class="stat-inline">' + total + " 个仓库</span>"];
      if (pending === total && total > 0) {
        parts.push('<span class="stat-inline tone-muted">尚未检查远端状态</span>');
      } else {
        if (aligned) parts.push('<span class="stat-inline tone-muted">' + aligned + " 已对齐</span>");
        if (attention) parts.push('<span class="stat-inline tone-warn">' + attention + " 需处理</span>");
        parts.push('<span class="stat-inline">' + (checked ? "上次检查 " + UI.relTime(checked) : "尚未检查远端状态") + "</span>");
      }
      html = parts.join('<span class="dot-sep" aria-hidden="true">·</span>');
    }
    els.statusLine.innerHTML = html;
  }

  function syncPlan() {
    const picked = selectedNames();
    if (picked.length) return { names: picked, label: "同步所选 " + picked.length + " 个" };
    const attention = currentRows().filter(needsAttention).map((row) => row.name);
    if (attention.length) return { names: attention, label: "同步 " + attention.length + " 个" };
    return { names: currentRows().map((row) => row.name), label: "同步全部" };
  }

  function renderHeadButtons() {
    if (!els.syncBtn) return;
    const plan = syncPlan();
    els.syncBtn.textContent = plan.label;
    els.syncBtn.disabled = S.busy || plan.names.length === 0;
    els.checkBtn.disabled = S.busy || currentRows().length === 0;
    els.checkToggle.disabled = S.busy || currentRows().length === 0;
    els.addBtn.disabled = S.busy;
    renderRunBar();
  }

  function renderRunBar() {
    if (!els.runBar) return;
    if (els.scroll) els.scroll.setAttribute("aria-busy", S.run ? "true" : "false");
    if (!S.run) {
      els.runBar.hidden = true;
      return;
    }
    els.runBar.hidden = false;
    const run = S.run;
    const elapsed = Math.max(1, Math.round((Date.now() - run.startedAt) / 1000));
    const pct = run.total ? Math.min(100, Math.round((run.done / run.total) * 100)) : 0;
    els.runLabel.textContent = run.verb + "中 " + run.done + "/" + run.total + " · 已用 " + elapsed + "s";
    els.progressFill.style.width = pct + "%";
    els.progress.setAttribute("aria-valuenow", String(pct));
  }

  function renderTabs() {
    if (!els.tabs) return;
    if (els.toolbar) els.toolbar.hidden = !S.directories.length;
    if (!S.directories.length) {
      els.tabs.innerHTML = "";
      return;
    }
    els.tabs.innerHTML = S.directories.map((directory) => {
      const count = S.repos.filter((row) => row.directoryId === directory.id).length;
      const selected = directory.id === S.directoryId ? "true" : "false";
      return '<button type="button" class="dir-tab" role="tab" aria-selected="' + selected + '"' + (S.busy ? ' aria-disabled="true"' : "") + ' data-directory="' + directory.id + '" title="' + esc(directory.path) + '">' +
        "<span>" + esc(tabLabel(directory)) + '</span><span class="count">' + count + "</span></button>";
    }).join("");
  }

  function renderFilters() {
    if (!els.filters) return;
    if (!S.directories.length) {
      els.filters.innerHTML = "";
      return;
    }
    const base = currentRows().filter(matchesQuery);
    els.filters.innerHTML = FILTERS.map(([id, label]) => {
      const count = id === "all" ? base.length : base.filter((row) => matchesFilterFor(id, row)).length;
      const pressed = S.filter === id ? "true" : "false";
      let tone = "";
      if (id === "failed" && count) tone = " tone-danger";
      else if ((id === "dirty" || id === "behind") && count) tone = " tone-warn";
      else if (id === "switching" && count) tone = " tone-accent";
      return '<button type="button" class="chip" data-filter="' + id + '" aria-pressed="' + pressed + '">' + label +
        '<span class="count' + tone + '">' + count + "</span></button>";
    }).join("");
  }

  function matchesFilterFor(id, row) {
    if (id === "all") return true;
    if (id === "attention") return needsAttention(row);
    if (id === "failed") return Boolean(row.failed);
    if (id === "dirty") return Boolean(row.dirty);
    if (id === "switching") return Boolean(row.switching);
    if (id === "behind") return Boolean(row.behind);
    return true;
  }

  function renderSelection() {
    if (!els.selectionBar) return;
    const names = selectedNames();
    document.body.classList.toggle("has-selection", names.length > 0);
    if (!names.length) {
      els.selectionBar.hidden = true;
      return;
    }
    els.selectionBar.hidden = false;
    els.selectionCount.textContent = String(names.length);
    els.selectionSync.textContent = "同步所选 " + names.length + " 个";
    els.selectionSync.disabled = S.busy;
  }

  function renderContent(options) {
    if (!els.scroll) return;
    const opts = options || {};
    if (S.editPopover) closeBranchEditor();
    if (S.menuPopover) { S.menuPopover.close(); S.menuPopover = null; }
    const scrollTop = els.scroll.scrollTop;
    const active = document.activeElement;
    const focusName = active && active.matches && active.matches("tr.repo-row:not(.paused-row)") ? active.dataset.name : null;
    const parts = [];

    if (S.loading && !S.loaded) {
      parts.push(skeletonHTML());
    } else if (S.error) {
      parts.push(stateCard({
        tone: "danger",
        icon: "alert",
        title: "清单读取失败",
        text: S.error,
        actions: '<button type="button" class="btn primary" data-empty-action="retry-load">重试</button>',
      }));
    } else if (!S.directories.length) {
      parts.push(stateCard({
        tone: "accent",
        icon: "folder",
        title: "先把代码目录加进来",
        text: "工作台按目录管理仓库。选一个常用代码目录，之后可以随时添加或停用仓库。",
        actions: '<button type="button" class="btn primary" data-empty-action="pick">选择目录</button>' +
          '<button type="button" class="btn ghost" data-empty-action="manual">手动输入路径</button>',
      }));
    } else {
      const rows = currentRows();
      const base = rows.filter(matchesQuery);
      const visible = base.filter(matchesFilter);
      const attention = base.filter(needsAttention).length;
      if (S.summary) parts.push(summaryHTML());
      if (!rows.length) {
        parts.push(stateCard({
          tone: "accent",
          icon: "inbox",
          title: tabLabel(S.directories.find((item) => item.id === S.directoryId) || { path: "" }) + " 里还没有启用的仓库",
          text: "新增一个仓库，或者从下面未启用的记录里恢复。",
          compact: true,
          actions: '<button type="button" class="btn primary" data-empty-action="add">新增仓库</button>' +
            (pausedRows().length ? '<button type="button" class="btn ghost" data-empty-action="show-paused">查看未启用 ' + pausedRows().length + "</button>" : ""),
        }));
      } else if (!base.length) {
        parts.push(noteHTML("没有匹配「" + esc(S.query) + "」的仓库。", '<button type="button" class="btn quiet small" data-empty-action="clear-filter">清除搜索</button>'));
      } else if (!visible.length) {
        parts.push(noteHTML("没有「" + filterLabel() + "」的仓库。", '<button type="button" class="btn quiet small" data-empty-action="clear-filter">清除筛选</button>'));
      } else {
        if (!attention && S.filter === "all" && !S.query && !S.summary) {
          const checked = S.lastChecked[S.directoryId];
          parts.push(noteHTML("全部 " + rows.length + " 个仓库都在目标分支。", '<span class="notice-meta">' + (checked ? "上次检查 " + UI.relTime(checked) : "尚未检查") + '</span><button type="button" class="btn quiet small" data-empty-action="check">再检查一次</button>', "success"));
        }
        parts.push(tableHTML(visible));
      }
      if (pausedRows().length) parts.push(pausedHTML());
    }
    els.scroll.innerHTML = parts.join("");
    updateSelectAll();
    els.scroll.scrollTop = scrollTop;
    if (focusName) {
      const tr = els.scroll.querySelector('tr.repo-row[data-name="' + cssEscape(focusName) + '"]');
      if (tr) tr.focus({ preventScroll: true });
    }
  }

  function filterLabel() {
    const found = FILTERS.find(([id]) => id === S.filter);
    return found ? found[1] : "全部";
  }

  function skeletonHTML() {
    return '<div class="skeleton" aria-hidden="true"><div class="sk-head"></div>' + Array.from({ length: 7 }).map(() => '<div class="sk-row"></div>').join("") + "</div>";
  }

  function stateCard(config) {
    return '<div class="state-card' + (config.compact ? " compact" : "") + '">' +
      '<div class="state-icon tone-' + config.tone + '">' + icon(config.icon) + "</div>" +
      "<h2>" + esc(config.title) + "</h2>" +
      "<p>" + esc(config.text) + "</p>" +
      '<div class="state-actions">' + config.actions + "</div>" +
    "</div>";
  }

  function noteHTML(text, actionHTML, tone) {
    return '<div class="notice' + (tone ? " tone-" + tone : "") + '"><span>' + text + "</span>" +
      '<span class="notice-actions">' + (actionHTML || "") + "</span></div>";
  }

  function summaryCounts() {
    const summary = S.summary || {};
    const rows = (summary.names || []).map(repoByName).filter(Boolean);
    if (summary.verb === "检查") {
      const count = (fn) => rows.filter(fn).length;
      return {
        uptodate: count((row) => isUpToDate(row) && !needsAttention(row)),
        behind: count((row) => row.behind),
        switching: count((row) => row.switching),
        dirty: count((row) => row.dirty),
        missing: count((row) => row.kind === "missing"),
        failed: count((row) => row.failed && row.kind !== "missing"),
        pending: count((row) => isPending(row)),
      };
    }
    const kinds = summary.kinds || {};
    return {
      updated: kinds.updated || 0,
      switched: kinds.switched || 0,
      uptodate: kinds.uptodate || 0,
      skipped: kinds.skipped || 0,
      missing: kinds.missing || 0,
      failed: kinds.failed || 0,
    };
  }

  function summaryHTML() {
    const summary = S.summary;
    const counts = summaryCounts();
    const items = [];
    const add = (value, label, tone) => {
      if (!value) return;
      items.push('<span class="summary-stat' + (tone ? " tone-" + tone : "") + '"><b>' + value + "</b> " + label + "</span>");
    };
    if (summary.verb === "检查") {
      add(counts.uptodate, "已最新");
      add(counts.behind, "落后", "warn");
      add(counts.switching, "将切换", "accent");
      add(counts.dirty, "有改动", "warn");
      add(counts.missing, "无此分支", "danger");
      add(counts.failed, "失败", "danger");
    } else {
      add(counts.updated, "已更新");
      add(counts.switched, "已切换");
      add(counts.uptodate, "已最新");
      add(counts.skipped, "已跳过", "warn");
      add(counts.missing, "无此分支", "danger");
      add(counts.failed, "失败", "danger");
    }
    if (!items.length) {
      items.push('<span class="summary-stat"><b>' + (summary.total || 0) + "</b> 个仓库已处理</span>");
    }
    const failedNames = (summary.names || []).filter((name) => {
      const row = repoByName(name);
      return row && (row.failed || row.kind === "missing");
    });
    S.lastFailed = failedNames;
    const elapsed = Math.max(1, Math.round((summary.elapsedMs || 0) / 1000));
    return '<section class="summary-card" role="status">' +
      '<div class="summary-head"><span class="summary-title">' + (summary.verb === "检查" ? "检查完成" : "同步完成") + "</span>" +
      '<span class="summary-time">' + (summary.total || 0) + " 个仓库 · 用时 " + elapsed + "s</span>" +
      '<button type="button" class="icon-btn" data-summary-close aria-label="关闭汇总">' + icon("x") + "</button></div>" +
      '<div class="summary-counts">' + items.join("") + "</div>" +
      (failedNames.length
        ? '<div class="summary-actions"><button type="button" class="btn ghost small" data-summary-retry>重试失败 ' + failedNames.length + " 个</button>" +
          '<button type="button" class="btn quiet small" data-empty-action="show-failed">查看失败</button></div>'
        : "") +
    "</section>";
  }

  function tableHTML(rows) {
    const attention = rows.filter(needsAttention);
    const aligned = rows.filter((row) => !needsAttention(row));
    attention.sort((a, b) => rank(a) - rank(b) || a.order - b.order);
    const filtering = S.filter !== "all" || Boolean(S.query);
    const alignedOpen = filtering ? true : S.collapsed.aligned === null ? attention.length === 0 : S.collapsed.aligned;
    let html = '<table class="repo-table"><caption class="sr-only">仓库状态列表</caption>' +
      '<colgroup><col class="col-check"><col class="col-name"><col><col class="col-actions"></colgroup>' +
      "<thead><tr>" +
        '<th class="cell-check"><label class="check-hit"><input type="checkbox" class="row-check" id="select-all" aria-label="选择全部可见仓库"></label></th>' +
        '<th scope="col" class="cell-name">仓库</th>' +
        '<th scope="col" class="cell-status">状态</th>' +
        '<th scope="col" class="cell-actions"><span class="sr-only">操作</span></th>' +
      "</tr></thead><tbody>";
    if (attention.length) {
      html += groupRowHTML("attention", attention.length, true, filtering);
      html += attention.map(rowHTML).join("");
    }
    if (aligned.length) {
      const open = alignedOpen;
      html += groupRowHTML("aligned", aligned.length, open, filtering, attention.length ? "已对齐" : "全部仓库");
      if (open) html += aligned.map(rowHTML).join("");
    }
    html += "</tbody></table>";
    return html;
  }

  function rank(row) {
    if (row.failed) return row.kind === "missing" ? 0 : 0;
    if (row.dirty) return 1;
    if (row.switching) return 2;
    if (row.behind) return 3;
    return 4;
  }

  function groupRowHTML(group, count, open, filtering, label) {
    const title = label || GROUP_LABEL[group];
    const toggle = filtering
      ? '<span class="group-toggle static">' + icon("chevron-down") + "<span>" + title + '</span><span class="group-count">' + count + "</span></span>"
      : '<button type="button" class="group-toggle" data-group-toggle="' + group + '" aria-expanded="' + (open ? "true" : "false") + '">' +
        icon(open ? "chevron-down" : "chevron-right") + "<span>" + title + '</span><span class="group-count">' + count + "</span></button>";
    return '<tr class="group-row' + (group === "attention" ? " attention" : "") + '"><th colspan="4" scope="colgroup">' + toggle + "</th></tr>";
  }

  function pausedHTML() {
    const rows = pausedRows();
    const open = S.collapsed.paused;
    return '<section class="paused-section">' +
      '<button type="button" class="section-toggle" data-paused-toggle aria-expanded="' + (open ? "true" : "false") + '">' +
        icon(open ? "chevron-down" : "chevron-right") + "<span>未启用</span><span class=\"group-count\">" + rows.length + "</span></button>" +
      '<div class="paused-body"' + (open ? "" : " hidden") + ">" +
        '<table class="repo-table paused-table"><caption class="sr-only">未启用的仓库</caption>' +
          '<colgroup><col class="col-check"><col class="col-name"><col><col class="col-actions"></colgroup>' +
          '<thead><tr><th class="cell-check"></th><th scope="col">仓库</th><th scope="col">状态</th><th scope="col" class="cell-actions"><span class="sr-only">操作</span></th></tr></thead>' +
          "<tbody>" + rows.map(pausedRowHTML).join("") + "</tbody></table>" +
      "</div>" +
    "</section>";
  }

  function updateSelectAll() {
    const box = els.scroll.querySelector("#select-all");
    if (!box) return;
    const rows = Array.from(els.scroll.querySelectorAll("tr.repo-row:not(.paused-row)[data-name]"));
    const names = rows.map((row) => row.dataset.name);
    const selected = names.filter((name) => S.selected.has(name));
    box.checked = names.length > 0 && selected.length === names.length;
    box.indeterminate = selected.length > 0 && selected.length < names.length;
    box.disabled = names.length === 0;
  }

  function applySelection() {
    els.scroll.querySelectorAll("tr.repo-row:not(.paused-row)[data-name]").forEach((tr) => {
      const on = S.selected.has(tr.dataset.name);
      tr.classList.toggle("is-selected", on);
      const box = tr.querySelector("[data-check]");
      if (box) box.checked = on;
    });
    updateSelectAll();
  }

  function patchRow(id) {
    const row = repoById(id);
    if (!row) return;
    const tr = els.scroll.querySelector('tr.repo-row[data-id="' + id + '"]');
    if (!tr) return;
    const status = tr.querySelector(".cell-status");
    if (status) status.innerHTML = statusHTML(row);
    const actions = tr.querySelector(".cell-actions");
    if (actions) actions.innerHTML = '<span class="row-actions">' + primaryAction(row) + '<button type="button" class="icon-btn row-menu-btn" data-menu="' + row.id + '" aria-label="' + esc(row.name) + ' 的更多操作" aria-haspopup="menu">' + icon("more") + "</button></span>";
    tr.classList.toggle("is-selected", S.selected.has(row.name));
  }

  /* ---------- 事件处理 ---------- */

  function onTabClick(event) {
    const tab = event.target.closest("[data-directory]");
    if (!tab || S.busy) return;
    const id = Number(tab.dataset.directory);
    if (id === S.directoryId) return;
    rememberDirectory(id);
    S.selected.clear();
    S.summary = null;
    renderAll();
  }

  function onFilterClick(event) {
    const chip = event.target.closest("[data-filter]");
    if (!chip) return;
    S.filter = chip.dataset.filter;
    renderFilters();
    renderContent();
    updateSelectAll();
  }

  function onSearchInput() {
    if (S.searchTimer) window.clearTimeout(S.searchTimer);
    S.searchTimer = window.setTimeout(() => setQuery(els.search.value.trim()), 120);
  }

  function setQuery(value) {
    S.query = value;
    renderFilters();
    renderContent();
    updateSelectAll();
  }

  function onContentClick(event) {
    const target = event.target;
    const summaryClose = target.closest("[data-summary-close]");
    if (summaryClose) {
      S.summary = null;
      renderContent();
      return;
    }
    const summaryRetry = target.closest("[data-summary-retry]");
    if (summaryRetry) {
      const names = S.lastFailed.slice();
      if (names.length) runSync(names);
      return;
    }
    const groupToggle = target.closest("[data-group-toggle]");
    if (groupToggle) {
      const group = groupToggle.dataset.groupToggle;
      const currently = groupToggle.getAttribute("aria-expanded") === "true";
      S.collapsed[group] = !currently;
      renderContent();
      return;
    }
    if (target.closest("[data-paused-toggle]")) {
      S.collapsed.paused = !S.collapsed.paused;
      renderContent();
      return;
    }
    const emptyAction = target.closest("[data-empty-action]");
    if (emptyAction) {
      onEmptyAction(emptyAction.dataset.emptyAction);
      return;
    }
    const edit = target.closest("[data-edit]");
    if (edit) {
      const row = repoById(Number(edit.dataset.edit));
      if (row && !S.busy) openBranchEditor(row, edit);
      return;
    }
    const menu = target.closest("[data-menu]");
    if (menu) {
      const row = repoById(Number(menu.dataset.menu));
      if (row) openRowMenu(row, menu);
      return;
    }
    const menuPaused = target.closest("[data-menu-paused]");
    if (menuPaused) {
      const row = S.paused.find((item) => item.id === Number(menuPaused.dataset.menuPaused));
      if (row) openPausedMenu(row, menuPaused);
      return;
    }
    const sync = target.closest("[data-sync]");
    if (sync && !S.busy) {
      askSync([sync.dataset.sync]);
      return;
    }
    const retry = target.closest("[data-retry]");
    if (retry && !S.busy) {
      askSync([retry.dataset.retry]);
      return;
    }
    const checkOne = target.closest("[data-check-one]");
    if (checkOne && !S.busy) {
      runStatus([checkOne.dataset.checkOne], { fetchRemote: false });
      return;
    }
    const restore = target.closest("[data-restore]");
    if (restore && !S.busy) {
      enableRepo(Number(restore.dataset.restore));
      return;
    }
    const rowEl = target.closest("tr.repo-row:not(.paused-row)");
    if (rowEl && !target.closest("button, a, input, label")) rowEl.focus();
  }

  function onContentChange(event) {
    const box = event.target.closest("[data-check]");
    if (box) {
      toggleSelect(box.dataset.check, box.checked);
      return;
    }
    if (event.target.id === "select-all") {
      const checked = event.target.checked;
      els.scroll.querySelectorAll("tr.repo-row:not(.paused-row)[data-name]").forEach((tr) => {
        const name = tr.dataset.name;
        if (checked) S.selected.add(name);
        else S.selected.delete(name);
      });
      applySelection();
      renderHeadButtons();
      renderSelection();
    }
  }

  function toggleSelect(name, value) {
    if (value) S.selected.add(name);
    else S.selected.delete(name);
    applySelection();
    renderHeadButtons();
    renderSelection();
  }

  function clearSelection() {
    S.selected.clear();
    applySelection();
    renderHeadButtons();
    renderSelection();
  }

  function onEmptyAction(action) {
    if (action === "retry-load") return load();
    if (action === "pick") return pickDirectory().then((id) => { if (id) renderAll(); });
    if (action === "manual") return openSheet({ addingDirectory: true });
    if (action === "add") return openSheet();
    if (action === "clear-filter") {
      S.filter = "all";
      S.query = "";
      if (els.search) els.search.value = "";
      renderFilters();
      renderContent();
      updateSelectAll();
      return;
    }
    if (action === "check") {
      runStatus(currentRows().map((row) => row.name), { fetchRemote: false });
      return;
    }
    if (action === "show-failed") {
      S.filter = "failed";
      S.query = "";
      if (els.search) els.search.value = "";
      renderFilters();
      renderContent();
      updateSelectAll();
      return;
    }
    if (action === "show-paused") {
      S.collapsed.paused = true;
      renderContent();
      const section = els.scroll.querySelector(".paused-section");
      if (section) section.scrollIntoView({ block: "start" });
    }
  }

  function onSyncClick() {
    if (S.busy) return;
    const plan = syncPlan();
    if (plan.names.length) askSync(plan.names);
  }

  /* ---------- 操作流程 ---------- */

  async function askSync(names) {
    if (S.busy || !names.length) return;
    const pending = names.filter((name) => {
      const row = repoByName(name);
      return row && isPending(row);
    });
    if (pending.length) {
      const checked = await runStatus(names, { fetchRemote: false, verb: "检查", silent: true });
      if (!checked.ok) return;
    }
    const rows = names.map(repoByName).filter(Boolean);
    if (!rows.length) return;
    if (needsConfirm(rows)) openPreflight(rows);
    else runSync(rows.map((row) => row.name));
  }

  function openPreflight(rows) {
    const groups = [
      { label: "将切换分支", tone: "accent", rows: rows.filter((row) => row.switching) },
      { label: "将快进", tone: "warn", rows: rows.filter((row) => row.behind && !row.switching && !row.dirty && !row.failed) },
      { label: "会跳过（有未提交改动）", tone: "warn", rows: rows.filter((row) => row.dirty) },
      { label: "预计失败", tone: "danger", rows: rows.filter((row) => row.failed) },
      { label: "未检查（可能变化）", tone: "muted", rows: rows.filter((row) => isPending(row)) },
      { label: "已对齐", tone: "muted", rows: rows.filter((row) => !needsAttention(row)) },
    ].filter((group) => group.rows.length);
    let content = '<p class="modal-desc">范围：当前目录的 ' + rows.length + " 个仓库。有本地改动的会留在原地。</p>";
    content += '<div class="preflight">';
    for (const group of groups) {
      content += '<section class="preflight-group"><h3 class="tone-' + group.tone + '">' + group.label + '<span class="group-count">' + group.rows.length + "</span></h3><ul>";
      for (const row of group.rows) {
        content += "<li><span class=\"mono\">" + esc(row.name) + "</span><span class=\"preflight-status tone-" + statusOf(row).tone + "\">" + esc(statusOf(row).text) + "</span></li>";
      }
      content += "</ul></section>";
    }
    content += "</div>";
    UI.modal({
      title: "同步 " + rows.length + " 个仓库",
      content: content,
      actions: [
        { label: "取消", className: "btn ghost", autofocus: true },
        { label: "同步 " + rows.length + " 个", className: "btn primary", onClick: (close) => { close(); runSync(rows.map((row) => row.name)); } },
      ],
    });
  }

  function stopWaiting() {
    if (!S.controller) return;
    S.controller.abort();
  }

  async function runStatus(names, options) {
    const opts = options || {};
    const list = names.slice();
    if (!list.length) {
      UI.toast("没有可检查的仓库", { tone: "danger", timeout: 2600 });
      return { ok: false };
    }
    const query = list.map((name) => "name=" + encodeURIComponent(name)).join("&");
    const url = "/api/repos/status?fetch=" + (opts.fetchRemote ? "1" : "0") + "&" + query;
    return runStream(url, { method: "GET", verb: opts.verb || "检查", names: list });
  }

  async function runSync(names) {
    const list = names.slice();
    if (!list.length) return { ok: false };
    return runStream("/api/repos/sync", { method: "POST", body: { names: list }, verb: "同步", names: list });
  }

  async function runStream(url, options) {
    if (S.busy) return { ok: false };
    const opts = options || {};
    const names = (opts.names || []).slice();
    const generation = ++S.generation;
    S.busy = true;
    S.summary = null;
    S.run = { verb: opts.verb || "检查", total: names.length, done: 0, startedAt: Date.now() };
    names.forEach((name) => { const row = repoByName(name); if (row) row._running = true; });
    const controller = new AbortController();
    S.controller = controller;
    startRunTimer();
    closeBranchEditor();
    renderHeadButtons();
    renderContent();
    renderSelection();
    UI.announce((opts.verb || "检查") + " " + names.length + " 个仓库");
    let runError = "";
    let aborted = false;
    let retries = 0;
    try {
      for (;;) {
        const fetchOptions = { method: opts.method || "GET", signal: controller.signal };
        if (opts.body) {
          fetchOptions.headers = { "Content-Type": "application/json" };
          fetchOptions.body = JSON.stringify(opts.body);
        }
        const response = await fetch(url, fetchOptions);
        if (!response.ok || !response.body) {
          const data = await response.json().catch(() => ({}));
          runError = data.message || "请求没有完成";
          break;
        }
        await readEvents(response, (event) => {
          if (generation !== S.generation) return;
          if (event.type === "row") {
            if (event.row && event.row.name) {
              const row = repoByName(event.row.name);
              if (row) row._running = false;
              mergeRow(event.row);
              S.run.done += 1;
              patchRow(event.row.id);
              renderRunBar();
              scheduleLiveRefresh();
            }
          } else if (event.type === "error") {
            runError = event.message || "操作没有完成";
          } else if (event.type === "done") {
            S.summary = Object.assign({}, event.summary || {}, {
              verb: opts.verb || "检查",
              elapsedMs: Date.now() - S.run.startedAt,
              names: names.slice(),
            });
          }
        });
        const lockBusy = runError === "正在查看或同步，请等这一轮结束" && retries < 5;
        if (!lockBusy || generation !== S.generation) break;
        retries += 1;
        runError = "";
        await new Promise((resolve) => window.setTimeout(resolve, 400 * retries));
        S.run.done = 0;
        names.forEach((name) => { const row = repoByName(name); if (row) row._running = true; });
        renderContent();
      }
    } catch (error) {
      if (error.name === "AbortError") aborted = true;
      else runError = error.message || "和本机工作台的连接中断了";
    } finally {
      stopRunTimer();
      if (liveTimer) { window.clearTimeout(liveTimer); liveTimer = null; }
      names.forEach((name) => { const row = repoByName(name); if (row) row._running = false; });
      S.busy = false;
      S.run = null;
      if (!runError && !aborted && S.summary) {
        S.lastChecked[S.directoryId] = Date.now();
        writeLastChecked();
      }
      if (generation === S.generation) {
        renderAll();
      }
    }
    if (aborted) {
      UI.toast("已停止等待本页进度；后台操作可能仍在进行", { tone: "danger" });
      return { ok: false };
    }
    if (runError) {
      const retryRun = () => {
        if (opts.method === "POST") runSync(names);
        else runStatus(names, { fetchRemote: /fetch=1/.test(url) });
      };
      UI.toast(runError, {
        tone: "danger",
        action: { label: "重试", onClick: retryRun },
      });
      return { ok: false };
    }
    if (S.summary) {
      const kinds = S.summary.kinds || {};
      const text = "已完成：更新 " + (kinds.updated || 0) + " · 已最新 " + (kinds.uptodate || 0) + " · 失败 " + ((kinds.failed || 0) + (kinds.missing || 0));
      UI.announce(text);
    }
    return { ok: true };
  }

  function scheduleLiveRefresh() {
    if (liveTimer) return;
    liveTimer = window.setTimeout(() => {
      liveTimer = null;
      if (!S.run) return;
      if (S.editPopover || S.menuPopover) return;
      renderFilters();
      renderContent();
      renderSelection();
      updateSelectAll();
    }, 180);
  }

  function startRunTimer() {
    stopRunTimer();
    S.runTimer = window.setInterval(() => {
      if (S.run) renderRunBar();
    }, 700);
  }

  function stopRunTimer() {
    if (S.runTimer) {
      window.clearInterval(S.runTimer);
      S.runTimer = null;
    }
  }

  function readEvents(response, onEvent) {
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    return (async () => {
      for (;;) {
        const chunk = await reader.read();
        if (chunk.done) break;
        buffer += decoder.decode(chunk.value, { stream: true });
        buffer = buffer.replace(/\r\n/g, "\n");
        let split = buffer.indexOf("\n\n");
        while (split >= 0) {
          const block = buffer.slice(0, split);
          buffer = buffer.slice(split + 2);
          const line = block.split("\n").find((item) => item.startsWith("data:"));
          if (line) {
            try { onEvent(JSON.parse(line.slice(5).trim())); } catch (error) {}
          }
          split = buffer.indexOf("\n\n");
        }
      }
    })();
  }

  /* ---------- 分支编辑 ---------- */

  function closeBranchEditor() {
    if (S.editPopover) {
      const popover = S.editPopover;
      S.editPopover = null;
      popover.close();
    }
  }

  function openBranchEditor(row, anchor) {
    closeBranchEditor();
    if (S.menuPopover) { S.menuPopover.close(); S.menuPopover = null; }
    const content = document.createElement("div");
    content.className = "popover-form";
    content.innerHTML = '<p class="popover-title">目标分支 · <span class="mono">' + esc(row.name) + '</span></p><p class="field-hint">正在读取分支…</p>';
    const popover = UI.popover({ anchor: anchor, content: content, className: "branch-popover", align: "start", onClose: () => { S.editPopover = null; } });
    S.editPopover = popover;
    fetch("/api/directories/" + row.directoryId + "/repos/" + encodeURIComponent(row.name) + "/branches")
      .then(async (response) => {
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(data.message || "无法读取分支");
        return data;
      })
      .then((data) => {
        if (!popover.el.isConnected) return;
        renderBranchForm(popover, row, data);
      })
      .catch((error) => {
        if (!popover.el.isConnected) return;
        content.innerHTML = '<p class="popover-title">目标分支</p><p class="field-error">' + esc(error.message) + '</p>' +
          '<div class="popover-actions"><button type="button" class="btn ghost small" data-bp-cancel>关闭</button></div>';
        content.querySelector("[data-bp-cancel]").addEventListener("click", () => popover.close());
      });
  }

  function mountBranchPicker(host, options) {
    const stayLabel = "保持当前";
    const includeStay = options.includeStay !== false;
    let branches = (options.branches || []).slice();
    let value = options.value || "";
    let filtering = false;
    let active = 0;
    const listId = options.listId;
    host.classList.add("branch-picker");
    host.innerHTML =
      '<input type="search" class="input mono branch-query" role="combobox" aria-expanded="true" aria-autocomplete="list" aria-controls="' + listId + '" placeholder="搜索或输入分支" autocomplete="off" autocapitalize="off" spellcheck="false" aria-label="' + esc(options.label || "目标分支") + '">' +
      '<div class="choice-list branch-options" id="' + listId + '" role="listbox" aria-label="分支"></div>' +
      '<p class="branch-commit"></p>';
    const input = host.querySelector("input");
    const list = host.querySelector(".branch-options");
    const commit = host.querySelector(".branch-commit");

    function labelFor(next) {
      return next === "stay" ? stayLabel : (next || "");
    }

    const pinned = [];
    function remember(next) {
      if (!next || next === "stay" || branches.indexOf(next) >= 0 || pinned.indexOf(next) >= 0) return;
      pinned.push(next);
    }
    remember(value);

    function catalog() {
      const items = [];
      const seen = new Set();
      if (includeStay) items.push({ value: "stay", label: stayLabel, kind: "stay" });
      branches.concat(pinned).forEach((branch) => {
        if (!branch || branch === "stay" || seen.has(branch)) return;
        seen.add(branch);
        items.push({ value: branch, label: branch, kind: "branch" });
      });
      return items;
    }

    function visible() {
      const all = catalog();
      const query = filtering ? input.value.trim().toLowerCase() : "";
      if (!query) return all;
      const ranked = [];
      all.forEach((item, index) => {
        const label = item.label.toLowerCase();
        const raw = String(item.value).toLowerCase();
        let rank = -1;
        if (label.startsWith(query) || raw.startsWith(query)) rank = 0;
        else if (raw.split("/").some((part) => part.startsWith(query))) rank = 1;
        else if (label.includes(query) || raw.includes(query)) rank = 2;
        if (rank >= 0) ranked.push({ item: item, rank: rank, index: index });
      });
      ranked.sort((a, b) => a.rank - b.rank || a.index - b.index);
      const matches = ranked.map((entry) => entry.item);
      const text = input.value.trim();
      const exact = all.some((item) => item.value === text || item.label === text);
      if (text && !exact) matches.push({ value: text, label: "使用「" + text + "」", kind: "custom" });
      return matches;
    }

    function commitValue() {
      if (!input.value.trim()) return "";
      if (!filtering) return value;
      const items = visible();
      const item = items[active];
      return item ? item.value : "";
    }

    function reveal(node) {
      const top = node.offsetTop - list.offsetTop;
      const bottom = top + node.offsetHeight;
      if (top < list.scrollTop) list.scrollTop = top;
      else if (bottom > list.scrollTop + list.clientHeight) list.scrollTop = bottom - list.clientHeight;
    }

    function paint(shouldReveal) {
      const items = visible();
      if (active >= items.length) active = Math.max(0, items.length - 1);
      const chosen = commitValue();
      if (!items.length) {
        list.dataset.signature = "";
        list.innerHTML = '<p class="choice-empty">' + (filtering ? "没有匹配的分支" : "没有可选分支，可以直接输入") + "</p>";
        input.setAttribute("aria-activedescendant", "");
        commit.textContent = filtering ? "没有匹配的分支" : "从列表选择，或输入分支名";
        if (shouldReveal && options.onLayout) options.onLayout();
        return;
      }
      if (active < 0) active = 0;
      const signature = items.map((item) => item.kind + "\t" + item.value + "\t" + item.label).join("\n");
      if (list.dataset.signature !== signature) {
        const scrollTop = list.scrollTop;
        list.dataset.signature = signature;
        list.innerHTML = items.map((item, index) =>
          '<button type="button" tabindex="-1" class="choice" role="option" id="' + listId + "-" + index + '" data-index="' + index + '" title="' + esc(item.value) + '">' +
          '<span class="choice-mark" aria-hidden="true"></span><span class="choice-name mono">' + esc(item.label) + "</span></button>"
        ).join("");
        if (!shouldReveal) list.scrollTop = scrollTop;
      }
      list.querySelectorAll("[data-index]").forEach((button, index) => {
        const item = items[index];
        const on = index === active;
        const checked = item.value === chosen && (item.kind !== "custom" || index === active);
        button.classList.toggle("is-active", on);
        button.setAttribute("aria-selected", on ? "true" : "false");
        button.setAttribute("aria-checked", checked ? "true" : "false");
      });
      input.setAttribute("aria-activedescendant", listId + "-" + active);
      const current = items[active];
      if (current && current.kind === "custom") commit.textContent = "没有匹配的分支，将保存「" + current.value + "」";
      else if (chosen) commit.textContent = "";
      else commit.textContent = "从列表选择，或输入分支名";
      if (chosen && !(current && current.kind === "custom")) {
        commit.innerHTML = "将保存 <b>" + esc(labelFor(chosen)) + "</b>";
      }
      const node = list.querySelector(".is-active");
      if (shouldReveal && node) reveal(node);
      if (shouldReveal && options.onLayout) options.onLayout();
    }

    function notify() {
      if (options.onChange) options.onChange(commitValue());
    }

    function choose(item) {
      if (!item) return;
      value = item.value;
      remember(value);
      filtering = false;
      input.value = item.kind === "custom" ? item.value : labelFor(item.value);
      const items = visible();
      const found = items.findIndex((entry) => entry.kind !== "custom" && entry.value === value);
      active = found >= 0 ? found : 0;
      paint(true);
      notify();
      input.focus();
      input.select();
    }

    function syncFromInput() {
      const text = input.value.trim();
      filtering = text.length > 0;
      const items = visible();
      if (!text) {
        value = "";
        active = 0;
      } else {
        const exact = items.findIndex((item) => item.kind !== "custom" && (item.value === text || item.label === text));
        active = exact >= 0 ? exact : 0;
        value = filtering ? (items[active] ? items[active].value : text) : text;
      }
      paint(true);
      notify();
    }

    input.addEventListener("input", syncFromInput);
    host.addEventListener("keydown", (event) => {
      if (event.isComposing || event.keyCode === 229) return;
      if (event.key !== "ArrowDown" && event.key !== "ArrowUp" && event.key !== "Enter") return;
      if (event.target !== input) return;
      const items = visible();
      if (event.key === "ArrowDown") {
        event.preventDefault();
        event.stopPropagation();
        if (!items.length) return;
        active = Math.min(items.length - 1, active + 1);
        paint(true);
        if (filtering) notify();
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        event.stopPropagation();
        active = Math.max(0, active - 1);
        paint(true);
        if (filtering) notify();
      } else if (event.key === "Enter") {
        event.preventDefault();
        event.stopPropagation();
        if (items[active]) choose(items[active]);
      }
    });
    list.addEventListener("mousedown", (event) => {
      if (event.target.closest("[data-index]")) event.preventDefault();
    });
    list.addEventListener("click", (event) => {
      const button = event.target.closest("[data-index]");
      if (!button) return;
      choose(visible()[Number(button.dataset.index)]);
    });
    list.addEventListener("mousemove", (event) => {
      const button = event.target.closest("[data-index]");
      if (!button) return;
      const index = Number(button.dataset.index);
      if (index === active) return;
      active = index;
      paint(false);
      if (filtering) notify();
    });

    if (value) input.value = labelFor(value);
    const initial = visible();
    const start = initial.findIndex((item) => item.value === value);
    active = start >= 0 ? start : 0;
    paint(true);
    return {
      input: input,
      focus: function () {
        input.focus();
        input.select();
      },
      value: commitValue,
    };
  }

  function renderBranchForm(popover, row, data) {
    const content = popover.el;
    content.innerHTML =
      '<p class="popover-title">目标分支 · <span class="mono">' + esc(row.name) + "</span></p>" +
      '<div id="bp-picker"></div>' +
      '<p class="field-error" id="bp-error" hidden></p>' +
      '<p class="field-hint">方向键移动，回车填入。点保存后才写入清单。</p>' +
      '<div class="popover-actions"><button type="button" class="btn ghost small" data-bp-cancel>取消</button><button type="button" class="btn primary small" data-bp-save>保存</button></div>';
    const error = content.querySelector("#bp-error");
    const picker = mountBranchPicker(content.querySelector("#bp-picker"), {
      branches: data.branches || [],
      value: row.branch || "stay",
      includeStay: true,
      listId: "bp-list",
      label: row.name + " 的目标分支",
      onLayout: function () { popover.reposition(); },
    });
    content.querySelector("[data-bp-cancel]").addEventListener("click", () => popover.close());
    content.querySelector("[data-bp-save]").addEventListener("click", async () => {
      const next = picker.value();
      if (!next) {
        error.hidden = false;
        error.textContent = "目标分支不能为空";
        picker.focus();
        return;
      }
      if (next === (row.branch || "stay")) {
        popover.close();
        return;
      }
      const button = content.querySelector("[data-bp-save]");
      button.disabled = true;
      button.textContent = "保存中…";
      error.hidden = true;
      try {
        const payload = await requestJSON("/api/repos/" + row.id, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ branch: next }),
        });
        mergeResponse(payload);
        popover.close();
        UI.toast("已更新 " + row.name + " 的目标分支", { tone: "success" });
        renderAll();
      } catch (err) {
        button.disabled = false;
        button.textContent = "保存";
        error.hidden = false;
        error.textContent = err.message;
      }
    });
    popover.reposition();
    setTimeout(() => picker.focus(), 0);
  }

  /* ---------- 行内菜单 ---------- */

  function openRowMenu(row, anchor) {
    if (S.menuPopover) S.menuPopover.close();
    S.menuPopover = UI.menu({
      anchor: anchor,
      align: "end",
      label: row.name + " 的更多操作",
      items: [
        { label: "复制路径", icon: "copy", onClick: () => copyPath(row) },
        { label: "检查状态", icon: "check", disabled: S.busy, onClick: () => runStatus([row.name], { fetchRemote: false }) },
        { separator: true },
        { label: "停用", icon: "ban", danger: true, disabled: S.busy, onClick: () => confirmDisable(row) },
      ],
    });
  }

  function openPausedMenu(row, anchor) {
    if (S.menuPopover) S.menuPopover.close();
    S.menuPopover = UI.menu({
      anchor: anchor,
      align: "end",
      label: row.name + " 的更多操作",
      items: [
        { label: "复制路径", icon: "copy", onClick: () => copyPath(row) },
        { separator: true },
        { label: "从工作台移除", icon: "x", danger: true, disabled: S.busy, onClick: () => confirmRemove(row) },
      ],
    });
  }

  async function copyPath(row) {
    const path = (row.directory || "") + "/" + row.name;
    const ok = await UI.copy(path);
    UI.toast(ok ? "路径已复制" : "复制失败，请手动选择", { tone: ok ? "success" : "danger" });
  }

  function confirmDisable(row) {
    UI.confirm({
      title: "停用 " + row.name + "？",
      description: "停用后不再参与检查和同步。目标分支会保留，可以随时在下面的「未启用」里恢复。",
      confirmLabel: "停用",
      danger: true,
    }).then((ok) => {
      if (ok) disableRepo(row);
    });
  }

  async function disableRepo(row) {
    try {
      const payload = await requestJSON("/api/repos/" + row.id, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ enabled: false }),
      });
      S.selected.delete(row.name);
      mergeResponse(payload);
      UI.toast("已停用 " + row.name, { tone: "success" });
      renderAll();
    } catch (error) {
      UI.toast(error.message, { tone: "danger" });
    }
  }

  function confirmRemove(row) {
    UI.confirm({
      title: "从工作台移除 " + row.name + "？",
      description: "只从清单里去掉这条记录，磁盘上的仓库不会删除。目标分支 " + branchLabel(row) + " 也不会再记住。之后可以在「新增」里重新加入。",
      confirmLabel: "移除 " + row.name,
      danger: true,
    }).then((ok) => {
      if (ok) removeRepo(row);
    });
  }

  async function removeRepo(row) {
    try {
      const payload = await requestJSON("/api/repos/" + row.id, { method: "DELETE" });
      S.selected.delete(row.name);
      mergeResponse(payload);
      UI.toast("已从工作台移除 " + row.name, { tone: "success" });
      renderAll();
    } catch (error) {
      UI.toast(error.message, { tone: "danger" });
    }
  }

  async function enableRepo(id) {
    const row = S.paused.find((item) => item.id === id);
    try {
      const payload = await requestJSON("/api/repos/" + id, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ enabled: true }),
      });
      mergeResponse(payload);
      UI.toast(row ? "已启用 " + row.name : "已启用", { tone: "success" });
      renderAll();
      if (row) {
        const tr = els.scroll.querySelector('tr.repo-row[data-name="' + cssEscape(row.name) + '"]');
        if (tr) tr.scrollIntoView({ block: "center" });
      }
    } catch (error) {
      UI.toast(error.message, { tone: "danger" });
    }
  }

  /* ---------- 选择目录 ---------- */

  async function pickDirectory() {
    try {
      const data = await requestJSON("/api/directories/pick", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      if (data.cancelled) {
        UI.toast("没有选择目录", { tone: "muted", timeout: 2600 });
        return null;
      }
      mergeResponse(data);
      if (data.directoryId) rememberDirectory(data.directoryId);
      UI.toast("已添加目录", { tone: "success" });
      renderAll();
      return data.directoryId || null;
    } catch (error) {
      UI.toast(error.message || "无法打开文件夹窗口", { tone: "danger" });
      return null;
    }
  }

  /* ---------- 新增仓库 ---------- */

  function openSheet(prefill) {
    if (S.busy || S.sheet) return;
    const initial = prefill || {};
    S.sheet = {
      directoryId: initial.addingDirectory ? "" : S.directoryId || (S.directories[0] ? S.directories[0].id : ""),
      addingDirectory: Boolean(initial.addingDirectory) || !S.directories.length,
      manualPath: "",
      projects: [],
      projectQuery: "",
      project: "",
      loadingProjects: false,
      branches: [],
      currentBranch: "",
      branchMode: "stay",
      branch: "",
      branchCustom: false,
      enabled: true,
      saving: false,
    };
    const content = document.createElement("div");
    content.className = "sheet-content";
    content.innerHTML = sheetTemplate();
    const modal = UI.modal({
      variant: "sheet",
      title: "新增仓库",
      content: content,
      onClose: () => {
        S.sheet = null;
        S.sheetModal = null;
      },
      actions: [
        { label: "取消", className: "btn ghost", onClick: (close) => close() },
        { label: "添加仓库", className: "btn primary", disabled: true, onClick: () => saveSheet() },
      ],
    });
    S.sheetModal = modal;
    bindSheet(content, modal);
    renderSheetDirs();
    renderSheetProjects();
    renderSheetBranches();
    if (S.sheet.directoryId) loadProjects(S.sheet.directoryId);
    else content.querySelector("#sheet-newdir").hidden = false;
    updateSheetSave();
  }

  function sheetTemplate() {
    return `
      <p class="modal-desc">选择目录和项目，设置目标分支。添加后不会自动同步。</p>
      <fieldset class="field">
        <legend>目录</legend>
        <div class="row-inline">
          <select id="sheet-dir" class="input" data-autofocus aria-label="目录"></select>
          <button type="button" class="btn ghost" id="sheet-pick">选择目录…</button>
        </div>
        <p class="field-hint" id="sheet-dir-path"></p>
        <div id="sheet-newdir" class="newdir" hidden>
          <label class="field-label" for="sheet-path">目录路径</label>
          <div class="row-inline">
            <input id="sheet-path" class="input mono" type="text" placeholder="/Users/you/code/project" autocomplete="off">
            <button type="button" class="btn ghost" id="sheet-add-dir">添加目录</button>
          </div>
          <p class="field-hint">输入一个已存在的代码目录，或直接用系统窗口选择。</p>
        </div>
        <p class="field-error" id="err-dir" hidden></p>
      </fieldset>
      <fieldset class="field">
        <legend>项目 <span class="count-note" id="sheet-project-count"></span></legend>
        <input type="search" id="sheet-project-search" class="input" placeholder="搜索项目…" aria-label="搜索项目" autocomplete="off">
        <div class="choice-list" id="sheet-project-list" role="radiogroup" aria-label="项目"></div>
        <p class="field-error" id="err-project" hidden></p>
      </fieldset>
      <fieldset class="field">
        <legend>目标分支</legend>
        <div class="segmented" role="group" aria-label="目标分支方式">
          <button type="button" data-branch-mode="stay" aria-pressed="true">保持当前</button>
          <button type="button" data-branch-mode="pick" aria-pressed="false">指定分支</button>
        </div>
        <div id="sheet-branch-pick" hidden>
          <div id="sheet-branch"></div>
        </div>
        <p class="field-hint" id="sheet-branch-hint"></p>
        <p class="field-error" id="err-branch" hidden></p>
      </fieldset>
      <label class="check-row"><input type="checkbox" id="sheet-enabled" checked> 启用（参与检查与同步）</label>
    `;
  }

  function bindSheet(content, modal) {
    content.querySelector("#sheet-dir").addEventListener("change", onSheetDirChange);
    content.querySelector("#sheet-pick").addEventListener("click", onSheetPick);
    content.querySelector("#sheet-add-dir").addEventListener("click", onSheetAddDirectory);
    content.querySelector("#sheet-project-search").addEventListener("input", (event) => {
      S.sheet.projectQuery = event.target.value.trim();
      renderSheetProjects();
    });
    content.querySelector("#sheet-project-list").addEventListener("click", (event) => {
      const choice = event.target.closest("[data-project]");
      if (!choice) return;
      selectSheetProject(choice.dataset.project);
    });
    content.querySelectorAll("[data-branch-mode]").forEach((button) => {
      button.addEventListener("click", () => {
        S.sheet.branchMode = button.dataset.branchMode;
        renderSheetBranches();
        updateSheetSave();
      });
    });
    content.querySelector("#sheet-enabled").addEventListener("change", (event) => {
      S.sheet.enabled = event.target.checked;
    });
    const foot = modal.modal.querySelector(".modal-foot");
    if (foot) foot.dataset.sheet = "true";
  }

  function sheetEls() {
    if (!S.sheetModal) return {};
    const modal = S.sheetModal.modal;
    return {
      dir: modal.querySelector("#sheet-dir"),
      path: modal.querySelector("#sheet-dir-path"),
      newdir: modal.querySelector("#sheet-newdir"),
      projectList: modal.querySelector("#sheet-project-list"),
      projectCount: modal.querySelector("#sheet-project-count"),
      projectSearch: modal.querySelector("#sheet-project-search"),
      branchPick: modal.querySelector("#sheet-branch-pick"),
      branchSelect: modal.querySelector("#sheet-branch"),
      branchCustom: modal.querySelector("#sheet-branch-custom"),
      branchHint: modal.querySelector("#sheet-branch-hint"),
      save: modal.querySelector(".modal-foot .btn.primary"),
      note: modal.querySelector(".modal-foot-note"),
      errDir: modal.querySelector("#err-dir"),
      errProject: modal.querySelector("#err-project"),
      errBranch: modal.querySelector("#err-branch"),
    };
  }

  function renderSheetDirs() {
    const refs = sheetEls();
    if (!refs.dir) return;
    const options = S.directories.map((directory) => '<option value="' + directory.id + '">' + esc(directoryName(directory)) + " · " + esc(directory.path) + "</option>");
    options.push('<option value="new">添加目录…</option>');
    refs.dir.innerHTML = options.join("");
    refs.dir.value = S.sheet.addingDirectory || !S.sheet.directoryId ? "new" : String(S.sheet.directoryId);
    const current = S.directories.find((item) => item.id === Number(S.sheet.directoryId));
    refs.path.textContent = S.sheet.addingDirectory ? "" : current ? current.path : "";
    refs.newdir.hidden = !S.sheet.addingDirectory;
  }

  function renderSheetProjects() {
    const refs = sheetEls();
    if (!refs.projectList) return;
    if (S.sheet.loadingProjects) {
      refs.projectList.innerHTML = '<p class="choice-empty">正在读取项目…</p>';
      refs.projectCount.textContent = "";
      return;
    }
    if (S.sheet.addingDirectory) {
      refs.projectList.innerHTML = '<p class="choice-empty">先添加一个目录。</p>';
      refs.projectCount.textContent = "";
      return;
    }
    const query = S.sheet.projectQuery.toLowerCase();
    const projects = S.sheet.projects.filter((project) => project.name.toLowerCase().includes(query));
    refs.projectCount.textContent = projects.length + " 个可加入";
    if (!projects.length) {
      refs.projectList.innerHTML = '<p class="choice-empty">' + (S.sheet.projects.length ? "没有匹配的项目。" : "这个目录里没有可以加入的项目。") + "</p>";
      return;
    }
    refs.projectList.innerHTML = projects.map((project) =>
      '<button type="button" class="choice" role="radio" aria-checked="' + (project.name === S.sheet.project ? "true" : "false") + '" data-project="' + esc(project.name) + '">' +
        '<span class="choice-mark" aria-hidden="true"></span><span class="choice-name mono">' + esc(project.name) + "</span>" +
      "</button>"
    ).join("");
  }

  function renderSheetBranches() {
    const refs = sheetEls();
    if (!refs.branchSelect) return;
    const sheet = S.sheet;
    const pick = sheet.branchMode === "pick";
    refs.branchPick.hidden = !pick;
    if (pick) {
      mountBranchPicker(refs.branchSelect, {
        branches: sheet.branches || [],
        value: sheet.branch || "",
        includeStay: false,
        listId: "sheet-branch-list",
        label: "目标分支",
        onChange: (next) => {
          if (!S.sheet) return;
          S.sheet.branch = next;
          updateSheetSave();
        },
      });
    } else {
      refs.branchSelect.innerHTML = "";
    }
    if (sheet.currentBranch && pick) refs.branchHint.textContent = "当前在 " + sheet.currentBranch + "。输入可搜索，回车填入。";
    else refs.branchHint.textContent = "保持当前表示只做快进，不切换分支。";
    S.sheetModal.modal.querySelectorAll("[data-branch-mode]").forEach((button) => {
      button.setAttribute("aria-pressed", button.dataset.branchMode === sheet.branchMode ? "true" : "false");
    });
  }

  function updateSheetSave() {
    const refs = sheetEls();
    if (!refs.save) return;
    const sheet = S.sheet;
    const hasBranch = sheet.branchMode === "stay" || Boolean(sheet.branch);
    refs.save.disabled = sheet.saving || !sheet.directoryId || !sheet.project || !hasBranch;
  }

  async function onSheetDirChange() {
    const refs = sheetEls();
    const value = refs.dir.value;
    S.sheet.project = "";
    S.sheet.branches = [];
    S.sheet.projectQuery = "";
    if (refs.projectSearch) refs.projectSearch.value = "";
    if (value === "new") {
      S.sheet.addingDirectory = true;
      S.sheet.directoryId = "";
      S.sheet.projects = [];
      refs.newdir.hidden = false;
      renderSheetProjects();
      renderSheetBranches();
      updateSheetSave();
      return;
    }
    S.sheet.addingDirectory = false;
    S.sheet.directoryId = Number(value);
    refs.newdir.hidden = true;
    const current = S.directories.find((item) => item.id === S.sheet.directoryId);
    refs.path.textContent = current ? current.path : "";
    renderSheetBranches();
    updateSheetSave();
    await loadProjects(S.sheet.directoryId);
  }

  async function loadProjects(directoryId) {
    S.sheet.loadingProjects = true;
    renderSheetProjects();
    try {
      const data = await requestJSON("/api/directories/" + directoryId + "/available");
      if (!S.sheet || S.sheet.directoryId !== directoryId) return;
      S.sheet.projects = data.repos || [];
    } catch (error) {
      if (!S.sheet) return;
      S.sheet.projects = [];
      showSheetError("err-dir", error.message);
    } finally {
      if (S.sheet) {
        S.sheet.loadingProjects = false;
        renderSheetProjects();
        updateSheetSave();
      }
    }
  }

  async function selectSheetProject(name) {
    S.sheet.project = name;
    S.sheet.selectedBranch = "";
    renderSheetProjects();
    renderSheetBranches();
    updateSheetSave();
    const refs = sheetEls();
    if (refs.errProject) refs.errProject.hidden = true;
    try {
      const data = await requestJSON("/api/directories/" + S.sheet.directoryId + "/repos/" + encodeURIComponent(name) + "/branches");
      if (!S.sheet || S.sheet.project !== name) return;
      S.sheet.branches = data.branches || [];
      S.sheet.currentBranch = data.current || "";
      S.sheet.branchMode = "pick";
      S.sheet.branch = S.sheet.branches.includes(data.current) ? data.current : S.sheet.branches[0] || "";
      S.sheet.branchCustom = false;
      renderSheetBranches();
      updateSheetSave();
    } catch (error) {
      if (!S.sheet) return;
      showSheetError("err-project", error.message);
    }
  }

  async function onSheetPick() {
    const button = S.sheetModal.modal.querySelector("#sheet-pick");
    button.disabled = true;
    button.textContent = "正在等待…";
    try {
      const data = await requestJSON("/api/directories/pick", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      if (data.cancelled) return;
      mergeResponse(data);
      if (!S.sheet) { renderAll(); return; }
      if (data.directoryId) {
        S.sheet.directoryId = data.directoryId;
        S.sheet.addingDirectory = false;
        rememberDirectory(data.directoryId);
        renderSheetDirs();
        await loadProjects(data.directoryId);
      }
    } catch (error) {
      showSheetError("err-dir", error.message);
    } finally {
      if (S.sheetModal) {
        button.disabled = false;
        button.textContent = "选择目录…";
      }
    }
  }

  async function onSheetAddDirectory() {
    const refs = sheetEls();
    const path = (refs.path || {}).value ? refs.path.value.trim() : "";
    if (!path) {
      showSheetError("err-dir", "先填写目录路径");
      return;
    }
    const button = S.sheetModal.modal.querySelector("#sheet-add-dir");
    button.disabled = true;
    try {
      const data = await requestJSON("/api/directories", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: path }),
      });
      mergeResponse(data);
      if (!S.sheet) { renderAll(); return; }
      S.sheet.directoryId = data.directoryId;
      S.sheet.addingDirectory = false;
      rememberDirectory(data.directoryId);
      renderSheetDirs();
      await loadProjects(data.directoryId);
    } catch (error) {
      showSheetError("err-dir", error.message);
    } finally {
      if (S.sheetModal) button.disabled = false;
    }
  }

  function showSheetError(id, message) {
    const refs = sheetEls();
    const node = refs[id === "err-dir" ? "errDir" : id === "err-project" ? "errProject" : "errBranch"];
    if (!node) return;
    node.hidden = false;
    node.textContent = message;
  }

  function clearSheetErrors() {
    const refs = sheetEls();
    for (const key of ["errDir", "errProject", "errBranch"]) {
      if (refs[key]) {
        refs[key].hidden = true;
        refs[key].textContent = "";
      }
    }
  }

  async function saveSheet() {
    const sheet = S.sheet;
    if (!sheet || sheet.saving) return;
    clearSheetErrors();
    let invalid = false;
    if (!sheet.directoryId) {
      showSheetError("err-dir", "先选择目录");
      invalid = true;
    }
    if (!sheet.project) {
      showSheetError("err-project", "先选择项目");
      invalid = true;
    }
    if (sheet.branchMode === "pick" && !sheet.branch) {
      showSheetError("err-branch", "目标分支不能为空");
      invalid = true;
    }
    if (invalid) return;
    sheet.saving = true;
    updateSheetSave();
    const refs = sheetEls();
    const saveButton = refs.save;
    if (saveButton) saveButton.textContent = "添加中…";
    try {
      const payload = await requestJSON("/api/repos", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          directoryId: sheet.directoryId,
          name: sheet.project,
          branch: sheet.branchMode === "stay" ? "stay" : sheet.branch,
          enabled: sheet.enabled,
        }),
      });
      const name = sheet.project;
      mergeResponse(payload);
      rememberDirectory(sheet.directoryId);
      if (S.sheetModal) S.sheetModal.close();
      S.sheet = null;
      S.sheetModal = null;
      UI.toast("已添加 " + name, { tone: "success" });
      renderAll();
      requestAnimationFrame(() => {
        const tr = els.scroll.querySelector('tr.repo-row[data-name="' + cssEscape(name) + '"]');
        if (tr) tr.scrollIntoView({ block: "center" });
      });
    } catch (error) {
      sheet.saving = false;
      updateSheetSave();
      if (S.sheetModal) {
        const note = S.sheetModal.modal.querySelector(".modal-foot-note");
        if (note) {
          note.textContent = error.message;
          note.classList.add("tone-danger");
        }
      }
      const button = sheetEls().save;
      if (button) button.textContent = "添加仓库";
    }
  }

  /* ---------- 工具 ---------- */

  function cssEscape(value) {
    return window.CSS && CSS.escape ? CSS.escape(value) : String(value).replace(/"/g, '\\"');
  }

  window.workbenchPages.repos = { mount: mount, unmount: unmount };
})();
