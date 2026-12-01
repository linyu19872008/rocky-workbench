/* Environment doctor page: exception-first report with compact pass/skip views. */
(function () {
  "use strict";

  const UI = window.workbenchUI;
  const esc = UI.esc;
  const I18n = window.workbenchI18n;
  const t = (...a) => I18n.t(...a);
  const CATEGORY_ORDER = [
    "config",
    "disk",
    "tools",
    "workspace",
    "environment",
    "services",
    "certificates",
    "network",
  ];
  const EXAMPLE_MANIFEST = `version = 1

[doctor]
required_tools = ["python>=3.11", "git"]
min_free_gb = 2
warn_free_gb = 3
network = false
`;

  const S = {
    root: null,
    checks: [],
    summary: null,
    duration: 0,
    checkedAt: 0,
    manifestPath: "",
    manifestExists: false,
    network: false,
    running: false,
    error: "",
    controller: null,
    generation: 0,
    filter: "issues",
    userPickedFilter: false,
    query: "",
    incoming: [],
    configPath: "",
    cacheNetwork: false,
    cacheStale: false,
  };

  function mount(node) {
    S.root = node;
    reset();
    node.innerHTML = shellHTML();
    bind();
    render();
    loadConfig().then(() => {
      restoreCache();
      render();
    });
  }

  function unmount() {
    stop();
    S.root = null;
  }

  function reset() {
    S.checks = [];
    S.summary = null;
    S.duration = 0;
    S.checkedAt = 0;
    S.manifestPath = "";
    S.manifestExists = false;
    S.network = false;
    S.running = false;
    S.error = "";
    S.filter = "issues";
    S.userPickedFilter = false;
    S.query = "";
    S.incoming = [];
    S.configPath = "";
    S.cacheNetwork = false;
    S.cacheStale = false;
  }

  function cacheKey() {
    return "workbench-doctor:v1:" + encodeURIComponent(S.configPath || "default");
  }

  async function loadConfig() {
    try {
      const response = await fetch("/api/menus");
      if (!response.ok) return;
      const data = await response.json();
      S.configPath = data.configPath || "";
    } catch (error) {}
  }

  function restoreCache() {
    let raw = null;
    try {
      raw = window.localStorage.getItem(cacheKey());
    } catch (error) {
      return;
    }
    if (!raw) return;
    let cached = null;
    try {
      cached = JSON.parse(raw);
    } catch (error) {
      return;
    }
    if (!cached || cached.schema !== 1 || !Array.isArray(cached.checks) || !cached.summary) return;
    const checkedAt = Number(cached.checkedAt);
    if (!Number.isFinite(checkedAt)) return;
    const age = Date.now() - checkedAt;
    if (age < 0 || age > 24 * 60 * 60 * 1000) {
      try {
        window.localStorage.removeItem(cacheKey());
      } catch (error) {}
      return;
    }
    S.checks = cached.checks;
    S.summary = cached.summary;
    S.duration = Number(cached.durationMs) || 0;
    S.checkedAt = checkedAt;
    S.manifestPath = cached.manifestPath || "";
    S.manifestExists = Boolean(cached.manifestExists);
    S.cacheNetwork = Boolean(cached.network);
    S.cacheStale = age > 10 * 60 * 1000;
    S.filter = Number(cached.summary.fail) + Number(cached.summary.warn) > 0 ? "issues" : "passed";
    S.userPickedFilter = false;
  }

  function saveCache() {
    if (!S.summary || !S.checks.length || !S.checkedAt) return;
    try {
      window.localStorage.setItem(
        cacheKey(),
        JSON.stringify({
          schema: 1,
          checkedAt: S.checkedAt,
          durationMs: S.duration,
          network: S.network,
          manifestPath: S.manifestPath,
          manifestExists: S.manifestExists,
          summary: S.summary,
          checks: S.checks,
        })
      );
    } catch (error) {}
  }

  function clearCache() {
    try {
      window.localStorage.removeItem(cacheKey());
    } catch (error) {}
    S.checks = [];
    S.summary = null;
    S.duration = 0;
    S.checkedAt = 0;
    S.cacheNetwork = false;
    S.cacheStale = false;
    S.manifestPath = "";
    S.manifestExists = false;
    S.error = "";
    S.filter = "issues";
    S.userPickedFilter = false;
    S.incoming = [];
    render();
  }

  function shellHTML() {
    return `
      <section class="panel doctor-panel" aria-labelledby="doctor-title">
        <header class="panel-head">
          <div class="head-row">
            <div class="head-title">
              <h1 id="doctor-title">${esc(t("doctor.title"))}</h1>
              <p class="status-line" id="doctor-status" role="status" aria-live="polite">${esc(
                t("doctor.subtitle")
              )}</p>
            </div>
            <div class="head-actions doctor-actions">
              <label class="doctor-switch" title="${esc(t("doctor.network_hint"))}">
                <input type="checkbox" id="doctor-network">
                <span>${esc(t("doctor.network"))}</span>
              </label>
              <button type="button" class="btn primary" id="doctor-run">${esc(t("doctor.run"))}</button>
            </div>
          </div>
          <div class="doctor-toolbar" id="doctor-toolbar">
            <div class="doctor-filters" role="group" aria-label="${esc(t("doctor.title"))}">
              <button type="button" class="doctor-chip" data-filter="issues" aria-pressed="true"></button>
              <button type="button" class="doctor-chip" data-filter="passed" aria-pressed="false"></button>
              <button type="button" class="doctor-chip" data-filter="skipped" aria-pressed="false"></button>
              <button type="button" class="doctor-chip" data-filter="all" aria-pressed="false"></button>
            </div>
            <label class="doctor-search">
              <input id="doctor-search" type="search" placeholder="${esc(t("doctor.search"))}" aria-label="${esc(
                t("doctor.search")
              )}" autocomplete="off" spellcheck="false">
            </label>
          </div>
        </header>
        <div class="panel-scroll">
          <div id="doctor-banner"></div>
          <div id="doctor-body"></div>
        </div>
      </section>
      <style>
        .doctor-actions { align-items: center; gap: 12px; }
        .doctor-switch { display: inline-flex; align-items: center; gap: 7px; font-size: var(--fs-12); color: var(--text-2); }
        .doctor-switch input { accent-color: var(--accent); }
        .doctor-toolbar { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; padding: 4px 0 10px; }
        .doctor-toolbar[hidden] { display: none; }
        .doctor-filters { display: flex; flex-wrap: wrap; gap: 4px; }
        .doctor-chip { border: 1px solid var(--border); background: var(--panel); color: var(--text-2); border-radius: 999px; padding: 4px 10px; font-size: var(--fs-12); cursor: pointer; }
        .doctor-chip:hover { border-color: var(--border-strong); }
        .doctor-chip[aria-pressed="true"] { border-color: var(--accent); color: var(--accent); background: var(--accent-soft); }
        .doctor-chip b { font-weight: 600; margin-left: 4px; }
        .doctor-search { margin-left: auto; }
        .doctor-search input { height: 30px; width: 190px; border: 1px solid var(--border); background: var(--panel); color: var(--text); border-radius: 6px; padding: 0 9px; font-size: var(--fs-12); }
        .doctor-banner { border: 1px solid var(--warn); background: var(--warn-soft); color: var(--text); border-radius: 8px; padding: 9px 12px; margin: 0 0 12px; font-size: var(--fs-12); }
        .doctor-banner.error { border-color: var(--danger); background: var(--danger-soft); color: var(--danger); }
        .doctor-banner-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
        .doctor-banner code { font-family: var(--mono, monospace); font-size: 11px; word-break: break-all; }
        .doctor-config { color: var(--text-3); font-size: var(--fs-12); margin: 0 0 12px; word-break: break-all; }
        .doctor-section-head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin: 16px 0 8px; }
        .doctor-section-head h2 { font-size: var(--fs-13); margin: 0; }
        .doctor-group-title { font-size: 11px; text-transform: uppercase; letter-spacing: .05em; color: var(--text-3); margin: 14px 0 6px; }
        .doctor-sub-title { font-size: 11px; color: var(--text-3); margin: 8px 0 4px; }
        .doctor-section-head .count { color: var(--text-3); font-weight: 400; }
        .doctor-section-head .btn { margin-left: auto; }
        .doctor-issue { border: 1px solid var(--border); border-left: 3px solid var(--warn); border-radius: 7px; background: var(--panel); padding: 10px 12px; margin-bottom: 8px; }
        .doctor-issue.fail { border-left-color: var(--danger); }
        .doctor-issue-head { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; }
        .doctor-issue h3 { font-size: var(--fs-13); margin: 0; }
        .doctor-issue p { margin: 6px 0 0; color: var(--text-2); font-size: var(--fs-12); }
        .doctor-fix { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 8px; color: var(--text-3); font-size: var(--fs-12); }
        .doctor-fix code { color: var(--text); background: var(--surface-2); padding: 3px 6px; border-radius: 4px; font-family: var(--mono, monospace); font-size: 11px; word-break: break-all; }
        .doctor-sev { font-size: 10px; font-weight: 700; letter-spacing: .04em; border-radius: 999px; padding: 1px 6px; }
        .doctor-sev.pass { color: var(--success); background: var(--success-soft); }
        .doctor-sev.warn { color: var(--warn); background: var(--warn-soft); }
        .doctor-sev.fail { color: var(--danger); background: var(--danger-soft); }
        .doctor-sev.skip { color: var(--text-3); background: var(--surface-2); }
        .doctor-tools { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
        .doctor-tool { border: 1px solid var(--border); border-radius: 7px; padding: 8px 10px; background: var(--panel); min-width: 0; }
        .doctor-tool strong { display: block; font-size: var(--fs-12); }
        .doctor-tool small { display: block; color: var(--text-3); font-size: 11px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .doctor-table-wrap { overflow-x: auto; border: 1px solid var(--border); border-radius: 7px; }
        .doctor-table { width: 100%; border-collapse: collapse; font-size: var(--fs-12); }
        .doctor-table th { text-align: left; white-space: nowrap; font-size: 10px; font-weight: 600; letter-spacing: .05em; text-transform: uppercase; color: var(--text-3); padding: 7px 10px; border-bottom: 1px solid var(--border); background: var(--surface-2); }
        .doctor-table th:first-child, .doctor-table td:first-child { width: 42px; white-space: nowrap; }
        .doctor-table td { padding: 7px 10px; border-bottom: 1px solid var(--border); vertical-align: top; }
        .doctor-table tr:last-child td { border-bottom: 0; }
        .doctor-table tr:hover td { background: var(--surface-2); }
        .doctor-table .name { font-weight: 500; white-space: nowrap; }
        .doctor-table .detail { color: var(--text-2); }
        .doctor-check { color: var(--success); font-weight: 700; width: 24px; }
        .doctor-compact { display: grid; gap: 4px; }
        .doctor-compact-row { display: flex; gap: 8px; align-items: baseline; padding: 5px 0; border-bottom: 1px solid var(--border); font-size: var(--fs-12); }
        .doctor-compact-row:last-child { border-bottom: 0; }
        .doctor-compact-row .name { font-weight: 500; white-space: nowrap; }
        .doctor-compact-row .detail { color: var(--text-2); min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
        .doctor-skip-row { display: flex; gap: 8px; align-items: baseline; padding: 7px 0; border-bottom: 1px solid var(--border); font-size: var(--fs-12); }
        .doctor-skip-row:last-child { border-bottom: 0; }
        .doctor-skip-row .name { font-weight: 500; }
        .doctor-skip-row .detail { color: var(--text-3); }
        .doctor-skip-row .btn { margin-left: auto; }
        .doctor-empty { color: var(--text-3); font-size: var(--fs-13); padding: 10px 0; }
        .doctor-empty-state { border: 1px dashed var(--border-strong); border-radius: 10px; padding: 42px 24px; text-align: center; margin-top: 10px; }
        .doctor-empty-state h2 { margin: 0 0 8px; font-size: var(--fs-16); }
        .doctor-empty-state p { margin: 0 auto 12px; max-width: 520px; color: var(--text-2); font-size: var(--fs-13); }
        .doctor-empty-state .btn { margin: 4px 0 10px; }
        .doctor-empty-note { color: var(--text-3) !important; font-size: var(--fs-12) !important; }
        .doctor-link { border: 0; background: none; color: var(--accent); font-size: var(--fs-12); cursor: pointer; padding: 0 4px; }
        .doctor-link:hover { text-decoration: underline; }
        @media (max-width: 760px) {
          .doctor-search { margin-left: 0; width: 100%; }
          .doctor-search input { width: 100%; }
          .doctor-tools { grid-template-columns: 1fr; }
          .doctor-issue-head { align-items: flex-start; }
          .doctor-issue .doctor-sev { margin-top: 2px; }
        }
      </style>
    `;
  }

  function bind() {
    S.root.querySelector("#doctor-run").addEventListener("click", run);
    S.root.querySelector("#doctor-network").addEventListener("change", (event) => {
      S.network = Boolean(event.target.checked);
      render();
    });
    S.root.querySelector("#doctor-search").addEventListener("input", (event) => {
      if (S.running) return;
      S.query = event.target.value.trim().toLowerCase();
      renderBody();
    });
    S.root.querySelectorAll("[data-filter]").forEach((button) => {
      button.addEventListener("click", () => {
        if (S.running) return;
        S.filter = button.getAttribute("data-filter") || "issues";
        S.userPickedFilter = true;
        render();
      });
    });
    S.root.addEventListener("click", async (event) => {
      const start = event.target.closest("[data-start]");
      if (start) {
        run();
        return;
      }
      const clear = event.target.closest("[data-clear-cache]");
      if (clear) {
        clearCache();
        return;
      }
      const copy = event.target.closest("[data-copy]");
      if (copy) {
        if (await UI.copy(copy.getAttribute("data-copy") || "")) {
          UI.toast(t("doctor.copied"), { tone: "success" });
        }
        return;
      }
      const all = event.target.closest("[data-copy-all]");
      if (all) {
        const fixes = Array.from(
          new Set(
            S.checks
              .filter((check) => check.severity === "fail" || check.severity === "warn")
              .map((check) => check.fix)
              .filter(Boolean)
          )
        );
        if (fixes.length && (await UI.copy(fixes.join("\n")))) {
          UI.toast(t("doctor.copied"), { tone: "success" });
        }
        return;
      }
      const example = event.target.closest("[data-copy-example]");
      if (example) {
        if (await UI.copy(EXAMPLE_MANIFEST)) {
          UI.toast(t("doctor.copied"), { tone: "success" });
        }
        return;
      }
      const enable = event.target.closest("[data-enable-network]");
      if (enable) {
        S.network = true;
        const toggle = S.root.querySelector("#doctor-network");
        if (toggle) toggle.checked = true;
        run();
      }
    });
  }

  async function run() {
    if (S.running) return;
    stop();
    const generation = ++S.generation;
    const hadResult = Boolean(S.summary && S.checks.length);
    const requestedNetwork = S.network;
    S.running = true;
    S.incoming = [];
    S.error = "";
    S.cacheStale = false;
    if (!hadResult) {
      S.checks = [];
      S.summary = null;
      S.duration = 0;
      S.checkedAt = 0;
      S.filter = "issues";
      S.userPickedFilter = false;
    }
    render();
    S.controller = new AbortController();
    try {
      const response = await fetch("/api/doctor/stream?network=" + (requestedNetwork ? "1" : "0"), {
        signal: S.controller.signal,
        headers: { Accept: "text/event-stream" },
      });
      if (!response.ok) throw new Error("HTTP " + response.status);
      await readEvents(response, (event) => {
        if (generation !== S.generation) return;
        if (event.type === "start") {
          S.manifestPath = event.manifestPath || "";
          S.manifestExists = Boolean(event.manifestExists);
          render();
        } else if (event.type === "result" && event.check) {
          if (hadResult) S.incoming.push(event.check);
          else S.checks.push(event.check);
          render();
        } else if (event.type === "done") {
          S.checks = hadResult ? S.incoming : S.checks;
          S.summary = event.summary || null;
          S.duration = event.durationMs || 0;
          S.checkedAt = Date.now();
          S.cacheStale = false;
          S.cacheNetwork = requestedNetwork;
          if (!S.userPickedFilter) {
            const counts = summarize();
            S.filter = counts.fail + counts.warn === 0 ? "passed" : "issues";
          }
          saveCache();
          render();
        } else if (event.type === "error") {
          S.error = event.message || "unknown error";
          render();
        }
      });
    } catch (error) {
      if (error && error.name !== "AbortError" && generation === S.generation) {
        S.error = error.message || String(error);
      }
    } finally {
      if (generation === S.generation) {
        S.running = false;
        render();
      }
    }
  }

  function stop() {
    if (S.controller) {
      S.controller.abort();
      S.controller = null;
    }
  }

  async function readEvents(response, onEvent) {
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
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
          try {
            onEvent(JSON.parse(line.slice(5).trim()));
          } catch (error) {}
        }
        split = buffer.indexOf("\n\n");
      }
    }
  }

  function summarize() {
    if (S.summary) return S.summary;
    const counts = { pass: 0, warn: 0, fail: 0, skip: 0 };
    for (const check of S.checks) {
      if (Object.prototype.hasOwnProperty.call(counts, check.severity)) counts[check.severity] += 1;
    }
    return counts;
  }

  function render() {
    if (!S.root) return;
    renderStatus();
    renderFilters();
    renderBanner();
    renderBody();
  }

  function renderStatus() {
    const status = S.root.querySelector("#doctor-status");
    const runButton = S.root.querySelector("#doctor-run");
    const counts = summarize();
    const hasResult = Boolean(S.summary && S.checks.length);
    let text = t("doctor.not_checked");
    if (S.running) {
      const progress = hasResult ? S.incoming.length : S.checks.length;
      text =
        (hasResult ? t("doctor.running_old") : t("doctor.running")) +
        " · " +
        t("doctor.progress", { n: progress });
    } else if (S.error) {
      text = t("doctor.error", { message: S.error });
    } else if (hasResult) {
      if (S.network !== S.cacheNetwork) {
        text = t("doctor.network_changed");
      } else if (S.cacheStale) {
        text = t("doctor.stale", { time: UI.relTime(S.checkedAt) });
      } else {
        if (counts.fail) text = t("doctor.blocked", { n: counts.fail });
        else if (counts.warn) text = t("doctor.advice", { n: counts.warn });
        else text = t("doctor.ready");
        text += " · " + t("doctor.duration", { ms: S.duration });
        if (S.checkedAt) text += " · " + UI.relTime(S.checkedAt);
      }
    }
    if (status) status.textContent = text;
    if (runButton) {
      runButton.disabled = S.running;
      runButton.textContent = S.running
        ? t("doctor.running")
        : hasResult
          ? t("doctor.rerun")
          : t("doctor.run");
    }
  }

  function renderFilters() {
    const counts = summarize();
    const values = {
      issues: counts.fail + counts.warn,
      passed: counts.pass,
      skipped: counts.skip,
      all: S.checks.length,
    };
    const hasData = Boolean(S.checks.length || S.running);
    const toolbar = S.root.querySelector("#doctor-toolbar");
    if (toolbar) toolbar.hidden = !hasData;
    const search = S.root.querySelector("#doctor-search");
    if (search) search.disabled = S.running;
    const network = S.root.querySelector("#doctor-network");
    if (network) network.disabled = S.running;
    S.root.querySelectorAll("[data-filter]").forEach((button) => {
      const key = button.getAttribute("data-filter") || "issues";
      button.disabled = S.running;
      button.innerHTML = esc(t("doctor.filter." + key)) + " <b>" + esc(String(values[key] || 0)) + "</b>";
      button.setAttribute("aria-pressed", key === S.filter ? "true" : "false");
    });
  }

  function renderBanner() {
    const target = S.root.querySelector("#doctor-banner");
    if (!target) return;
    if (S.error) {
      target.innerHTML =
        '<div class="doctor-banner error"><div class="doctor-banner-row"><strong>' +
        esc(t("doctor.error", { message: S.error })) +
        "</strong></div></div>";
      return;
    }
    if (S.manifestPath && !S.manifestExists) {
      target.innerHTML =
        '<div class="doctor-banner"><div class="doctor-banner-row"><strong>' +
        esc(t("doctor.manifest")) +
        ":</strong><code>" +
        esc(S.manifestPath) +
        "</code><span>" +
        esc(t("doctor.manifest_missing")) +
        '</span><button type="button" class="btn quiet small" data-copy-example>' +
        esc(t("doctor.copy_example")) +
        "</button></div></div>";
      return;
    }
    if (S.manifestPath) {
      const clear = S.running
        ? ""
        : '<button type="button" class="doctor-link" data-clear-cache>' +
          esc(t("doctor.clear_cache")) +
          "</button>";
      target.innerHTML =
        '<p class="doctor-config">' +
        esc(t("doctor.manifest")) +
        ": " +
        esc(S.manifestPath) +
        " " +
        clear +
        "</p>";
      return;
    }
    target.innerHTML = "";
  }

  function renderBody() {
    const target = S.root.querySelector("#doctor-body");
    if (!target) return;
    if (!S.checks.length) {
      target.innerHTML = S.running
        ? '<p class="doctor-empty">' + esc(t("doctor.running")) + "</p>"
        : renderEmptyState();
      return;
    }
    let html = "";
    if (S.filter === "issues") html = renderIssues(true);
    else if (S.filter === "passed") html = renderPassed(true);
    else if (S.filter === "skipped") html = renderSkipped(true);
    else html = renderIssues(false) + renderPassed(false) + renderSkipped(false);
    target.innerHTML = html || '<p class="doctor-empty">' + esc(emptyLabel()) + "</p>";
  }

  function renderEmptyState() {
    return (
      '<div class="doctor-empty-state"><h2>' +
      esc(t("doctor.empty_title")) +
      "</h2><p>" +
      esc(t("doctor.empty_body")) +
      '</p><button type="button" class="btn primary" data-start>' +
      esc(t("doctor.run")) +
      '</button><p class="doctor-empty-note">' +
      esc(t("doctor.empty_note")) +
      "</p></div>"
    );
  }

  function emptyLabel() {
    if (S.query) return t("doctor.no_results");
    if (S.filter === "issues") return t("doctor.no_issues");
    return t("doctor.empty");
  }

  function emptyText() {
    return S.running ? t("doctor.running") : emptyLabel();
  }

  function matches(check) {
    if (!S.query) return true;
    return [check.title, check.detail, check.id].join(" ").toLowerCase().includes(S.query);
  }

  function issues() {
    return S.checks
      .filter((check) => (check.severity === "fail" || check.severity === "warn") && matches(check))
      .sort((a, b) => {
        if (a.severity !== b.severity) return a.severity === "fail" ? -1 : 1;
        return String(a.title).localeCompare(String(b.title));
      });
  }

  function passed() {
    return S.checks.filter((check) => check.severity === "pass" && matches(check));
  }

  function skipped() {
    return S.checks.filter((check) => check.severity === "skip" && matches(check));
  }

  function renderIssues(showEmpty) {
    const items = issues();
    if (!items.length && !showEmpty) return "";
    const fixes = Array.from(new Set(items.map((check) => check.fix).filter(Boolean)));
    let html =
      '<div class="doctor-section-head"><h2>' +
      esc(t("doctor.filter.issues")) +
      ' <span class="count">' +
      esc(String(items.length)) +
      "</span></h2>";
    if (fixes.length) {
      html +=
        '<button type="button" class="btn quiet small" data-copy-all>' +
        esc(t("doctor.copy_all")) +
        "</button>";
    }
    html += "</div>";
    if (!items.length) {
      return html + '<p class="doctor-empty">' + esc(emptyText()) + "</p>";
    }
    return (
      html +
      items
        .map((check) => {
          const severity = check.severity === "fail" ? "fail" : "warn";
          const fix = check.fix
            ? '<div class="doctor-fix"><span>' +
              esc(t("doctor.fix")) +
              ":</span><code>" +
              esc(check.fix) +
              '</code><button type="button" class="btn quiet small" data-copy="' +
              esc(check.fix) +
              '">' +
              esc(t("doctor.copy")) +
              "</button></div>"
            : "";
          return (
            '<article class="doctor-issue ' +
            severity +
            '"><div class="doctor-issue-head"><span class="doctor-sev ' +
            severity +
            '">' +
            esc(t("doctor.severity." + severity)) +
            "</span><h3>" +
            esc(check.title || check.id) +
            "</h3></div>" +
            (check.detail ? "<p>" + esc(check.detail) + "</p>" : "") +
            fix +
            "</article>"
          );
        })
        .join("")
    );
  }

  function renderPassed(showEmpty) {
    const items = passed();
    if (!items.length && !showEmpty) return "";
    let html =
      '<div class="doctor-section-head"><h2>' +
      esc(t("doctor.filter.passed")) +
      ' <span class="count">' +
      esc(String(items.length)) +
      "</span></h2></div>";
    if (!items.length) {
      return html + '<p class="doctor-empty">' + esc(emptyText()) + "</p>";
    }
    const groups = groupByCategory(items);
    for (const category of CATEGORY_ORDER) {
      const checks = groups.get(category);
      if (!checks) continue;
      html += "<h3 class=\"doctor-group-title\">" + esc(categoryLabel(category)) + "</h3>";
      if (category === "tools") html += renderTools(checks);
      else if (category === "workspace") html += renderWorkspace(checks);
      else html += renderCompact(checks);
    }
    return html;
  }

  function groupByCategory(items) {
    const groups = new Map();
    for (const check of items) {
      if (!groups.has(check.category)) groups.set(check.category, []);
      groups.get(check.category).push(check);
    }
    return groups;
  }

  function renderTools(items) {
    return (
      '<div class="doctor-tools">' +
      items
        .map(
          (check) =>
            '<div class="doctor-tool"><strong>' +
            esc(check.title) +
            '</strong><small title="' +
            esc(check.detail) +
            '">' +
            esc(check.detail) +
            "</small></div>"
        )
        .join("") +
      "</div>"
    );
  }

  function renderWorkspace(items) {
    const directories = items.filter((check) => String(check.id).startsWith("dir."));
    const repositories = items.filter((check) => String(check.id).startsWith("repo."));
    let html = "";
    if (directories.length) {
      html +=
        "<h4 class=\"doctor-sub-title\">" +
        esc(t("doctor.directories")) +
        "</h4>" +
        renderTable(directories);
    }
    if (repositories.length) {
      html +=
        "<h4 class=\"doctor-sub-title\">" +
        esc(t("doctor.repositories")) +
        "</h4>" +
        renderTable(repositories);
    }
    if (!directories.length && !repositories.length) html += renderCompact(items);
    return html;
  }

  function renderTable(items) {
    return (
      '<div class="doctor-table-wrap"><table class="doctor-table" aria-label="' +
      esc(t("doctor.title")) +
      '"><thead><tr><th scope="col">' +
      esc(t("doctor.col.status")) +
      '</th><th scope="col">' +
      esc(t("doctor.col.name")) +
      '</th><th scope="col">' +
      esc(t("doctor.col.detail")) +
      "</th></tr></thead><tbody>" +
      items
        .map(
          (check) =>
            '<tr><td class="doctor-check">✓</td><td class="name">' +
            esc(check.title) +
            '</td><td class="detail">' +
            esc(check.detail) +
            "</td></tr>"
        )
        .join("") +
      "</tbody></table></div>"
    );
  }

  function renderCompact(items) {
    return (
      '<div class="doctor-compact">' +
      items
        .map(
          (check) =>
            '<div class="doctor-compact-row"><span class="name">' +
            esc(check.title) +
            '</span><span class="detail" title="' +
            esc(check.detail) +
            '">' +
            esc(check.detail) +
            "</span></div>"
        )
        .join("") +
      "</div>"
    );
  }

  function renderSkipped(showEmpty) {
    const items = skipped();
    if (!items.length && !showEmpty) return "";
    let html =
      '<div class="doctor-section-head"><h2>' +
      esc(t("doctor.filter.skipped")) +
      ' <span class="count">' +
      esc(String(items.length)) +
      "</span></h2></div>";
    if (!items.length) {
      return html + '<p class="doctor-empty">' + esc(emptyText()) + "</p>";
    }
    return (
      html +
      items
        .map((check) => {
          const action =
            check.id === "network"
              ? '<button type="button" class="btn quiet small" data-enable-network>' +
                esc(t("doctor.enable_network")) +
                "</button>"
              : "";
          return (
            '<div class="doctor-skip-row"><span class="doctor-sev skip">' +
            esc(t("doctor.severity.skip")) +
            '</span><span class="name">' +
            esc(check.title) +
            '</span><span class="detail">' +
            esc(check.detail) +
            "</span>" +
            action +
            "</div>"
          );
        })
        .join("")
    );
  }

  function categoryLabel(category) {
    const key = "doctor.category." + category;
    return I18n.hasKey(key) ? t(key) : category;
  }

  window.workbenchPages.doctor = { mount: mount, unmount: unmount };
})();
