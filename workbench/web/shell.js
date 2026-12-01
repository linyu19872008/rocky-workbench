/* 应用外壳：侧栏、主题、路由、菜单脚本加载。 */
const pages = {};
let currentPage = null;
let menuData = { menus: [], configPath: "" };

window.workbenchPages = pages;

async function boot() {
  const nav = document.getElementById("nav");
  let data;
  try {
    const response = await fetch("/api/menus");
    data = await response.json();
    if (!response.ok) throw new Error(data.message || "菜单读取失败");
  } catch (error) {
    nav.innerHTML = '<p class="side-error">菜单读取失败</p>';
    return;
  }
  menuData = data;
  buildNav(data.menus || []);
  mountThemeButton();
  mountDataButton();
  window.addEventListener("hashchange", () => openFromHash(menuData.menus));
  openFromHash(menuData.menus);
}

function buildNav(menus) {
  const nav = document.getElementById("nav");
  nav.innerHTML = "";
  const icons = { repos: "sync" };
  for (const menu of menus) {
    const link = document.createElement("a");
    link.className = "nav-item";
    link.href = menu.href;
    link.dataset.id = menu.id;
    link.innerHTML = workbenchUI.icon(icons[menu.id] || "inbox") + "<span>" + workbenchUI.esc(menu.label) + "</span>";
    nav.appendChild(link);
  }
}

function openFromHash(menus) {
  const list = menus && menus.length ? menus : menuData.menus;
  if (!list || !list.length) {
    document.getElementById("main").innerHTML = '<p class="missing">还没有可用的页面。</p>';
    return;
  }
  const id = (location.hash || "#/" + list[0].id).replace(/^#\//, "");
  const menu = list.find((item) => item.id === id) || list[0];
  document.querySelectorAll(".nav-item").forEach((link) => {
    if (link.dataset.id === menu.id) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  document.title = menu.label + " · Rocky Workbench";
  showPage(menu);
}

async function showPage(menu) {
  if (currentPage === menu.id) return;
  if (currentPage && pages[currentPage] && pages[currentPage].unmount) {
    pages[currentPage].unmount();
  }
  currentPage = menu.id;
  const main = document.getElementById("main");
  main.innerHTML = "";
  if (!pages[menu.id]) {
    try {
      await loadScript(`/pages/${menu.id}.js`);
    } catch (error) {
      if (currentPage !== menu.id) return;
      main.innerHTML = '<div class="app-error"><h1>页面没有加载</h1><p>找不到「' + workbenchUI.esc(menu.label) + '」的脚本。</p></div>';
      currentPage = null;
      return;
    }
  }
  if (currentPage !== menu.id) return;
  const page = pages[menu.id];
  if (!page) {
    main.innerHTML = '<div class="app-error"><h1>页面没有加载</h1><p>找不到「' + workbenchUI.esc(menu.label) + '」的页面。</p></div>';
    currentPage = null;
    return;
  }
  page.mount(main);
}

function loadScript(src) {
  return new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = src;
    script.onload = () => resolve();
    script.onerror = () => reject(new Error(src));
    document.body.appendChild(script);
  });
}

/* ---------- 主题 ---------- */

function savedTheme() {
  try {
    const value = localStorage.getItem("workbench-theme");
    return value === "light" || value === "dark" ? value : "system";
  } catch (error) {
    return "system";
  }
}

function themeIcon(theme) {
  return theme === "light" ? "sun" : theme === "dark" ? "moon" : "monitor";
}

function themeLabel(theme) {
  return theme === "light" ? "浅色" : theme === "dark" ? "深色" : "跟随系统";
}

function applyTheme(theme) {
  const chosen = theme === "light" || theme === "dark" ? theme : "system";
  if (chosen === "system") {
    document.documentElement.removeAttribute("data-theme");
    try { localStorage.removeItem("workbench-theme"); } catch (error) {}
  } else {
    document.documentElement.setAttribute("data-theme", chosen);
    try { localStorage.setItem("workbench-theme", chosen); } catch (error) {}
  }
  const button = document.getElementById("theme-btn");
  if (button) {
    button.innerHTML = workbenchUI.icon(themeIcon(chosen));
    button.title = "主题：" + themeLabel(chosen);
    button.setAttribute("aria-label", "主题：" + themeLabel(chosen));
  }
  document.querySelectorAll("[data-theme-value]").forEach((option) => {
    option.setAttribute("aria-checked", option.dataset.themeValue === chosen ? "true" : "false");
  });
  workbenchUI.announce("主题已切换为" + themeLabel(chosen));
}

function mountThemeButton() {
  const button = document.getElementById("theme-btn");
  applyTheme(savedTheme());
  button.addEventListener("click", () => {
    const current = savedTheme();
    const list = document.createElement("div");
    list.className = "menu theme-menu";
    for (const [value, label, icon] of [
      ["system", "跟随系统", "monitor"],
      ["light", "浅色", "sun"],
      ["dark", "深色", "moon"],
    ]) {
      const option = document.createElement("button");
      option.type = "button";
      option.className = "menu-item theme-option";
      option.dataset.themeValue = value;
      option.setAttribute("role", "menuitemradio");
      option.setAttribute("aria-checked", value === current ? "true" : "false");
      option.innerHTML = workbenchUI.icon(icon) + "<span>" + label + "</span>" + workbenchUI.icon("check", "check-mark");
      option.addEventListener("click", () => {
        applyTheme(value);
        popover.close();
        button.focus();
      });
      list.appendChild(option);
    }
    const popover = workbenchUI.popover({ anchor: button, content: list, role: "dialog", label: "主题", align: "start", focusFirst: true });
  });
}

function mountDataButton() {
  const button = document.getElementById("data-btn");
  button.innerHTML = workbenchUI.icon("database");
  button.addEventListener("click", () => {
    const content = document.createElement("div");
    content.className = "data-popover";
    content.innerHTML =
      '<p class="data-title">清单文件</p>' +
      '<p class="data-path mono">' + workbenchUI.esc(menuData.configPath || "未知") + "</p>" +
      '<p class="data-note">仓库清单与目标分支存在这个本机 SQLite 文件里，页面和命令行共用。</p>' +
      '<button type="button" class="btn ghost small" id="data-copy">' + workbenchUI.icon("copy") + "复制路径</button>";
    const popover = workbenchUI.popover({ anchor: button, content: content, role: "dialog", label: "数据文件", align: "start" });
    content.querySelector("#data-copy").addEventListener("click", async () => {
      const ok = await workbenchUI.copy(menuData.configPath || "");
      popover.close();
      workbenchUI.toast(ok ? "路径已复制" : "复制失败，请手动选择", { tone: ok ? "success" : "danger" });
    });
  });
}

boot();
