/* App shell: sidebar, theme, language, routing, page scripts. */
const pages = {};
let currentPage = null;
let menuData = { menus: [], configPath: "" };

window.workbenchPages = pages;

function t(key, args) {
  return window.workbenchI18n ? window.workbenchI18n.t(key, args) : key;
}

function menuLabel(menu) {
  const key = "nav." + menu.id;
  if (window.workbenchI18n && window.workbenchI18n.hasKey(key)) return t(key);
  return menu.label || menu.id;
}

async function boot() {
  const nav = document.getElementById("nav");
  let data;
  try {
    const response = await fetch("/api/menus");
    data = await response.json();
    if (!response.ok) throw new Error(data.message || t("shell.menu_failed"));
  } catch (error) {
    nav.innerHTML = '<p class="side-error">' + workbenchUI.esc(t("shell.menu_failed")) + "</p>";
    return;
  }
  menuData = data;
  applyStaticChrome();
  buildNav(data.menus || []);
  mountThemeButton();
  mountLanguageButton();
  mountDataButton();
  window.addEventListener("hashchange", () => openFromHash(menuData.menus));
  window.addEventListener("workbench-localechange", onLocaleChange);
  openFromHash(menuData.menus);
}

function applyStaticChrome() {
  const skip = document.querySelector(".skip-link");
  if (skip) skip.textContent = t("skip.link");
  const brandSub = document.querySelector(".brand-sub");
  if (brandSub) brandSub.textContent = t("brand.sub");
  const nav = document.getElementById("nav");
  if (nav) nav.setAttribute("aria-label", t("nav.aria"));
  const themeBtn = document.getElementById("theme-btn");
  if (themeBtn) {
    themeBtn.title = t("shell.theme");
    themeBtn.setAttribute("aria-label", t("shell.theme"));
  }
  const langBtn = document.getElementById("lang-btn");
  if (langBtn) {
    const label = t("shell.language_value", { label: languageLabel(workbenchI18n.getLocale()) });
    langBtn.title = label;
    langBtn.setAttribute("aria-label", label);
  }
  const dataBtn = document.getElementById("data-btn");
  if (dataBtn) {
    dataBtn.title = t("shell.data");
    dataBtn.setAttribute("aria-label", t("shell.data"));
  }
}

function onLocaleChange() {
  applyStaticChrome();
  buildNav(menuData.menus || []);
  const list = menuData.menus || [];
  if (!list.length) return;
  const id = currentPage || list[0].id;
  const menu = list.find((item) => item.id === id) || list[0];
  document.title = menuLabel(menu) + " · Rocky Workbench";
  applyTheme(savedTheme(), { quiet: true });
  applyLanguageButton();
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
    link.innerHTML = workbenchUI.icon(icons[menu.id] || "inbox") + "<span>" + workbenchUI.esc(menuLabel(menu)) + "</span>";
    if (currentPage === menu.id) link.setAttribute("aria-current", "page");
    nav.appendChild(link);
  }
}

function openFromHash(menus) {
  const list = menus && menus.length ? menus : menuData.menus;
  if (!list || !list.length) {
    document.getElementById("main").innerHTML = '<p class="missing">' + workbenchUI.esc(t("shell.no_pages")) + "</p>";
    return;
  }
  const id = (location.hash || "#/" + list[0].id).replace(/^#\//, "");
  const menu = list.find((item) => item.id === id) || list[0];
  document.querySelectorAll(".nav-item").forEach((link) => {
    if (link.dataset.id === menu.id) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  document.title = menuLabel(menu) + " · Rocky Workbench";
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
      main.innerHTML =
        '<div class="app-error"><h1>' +
        workbenchUI.esc(t("shell.page_missing_title")) +
        "</h1><p>" +
        workbenchUI.esc(t("shell.page_missing_body", { label: menuLabel(menu) })) +
        "</p></div>";
      currentPage = null;
      return;
    }
  }
  if (currentPage !== menu.id) return;
  const page = pages[menu.id];
  if (!page) {
    main.innerHTML =
      '<div class="app-error"><h1>' +
      workbenchUI.esc(t("shell.page_missing_title")) +
      "</h1><p>" +
      workbenchUI.esc(t("shell.page_missing_body", { label: menuLabel(menu) })) +
      "</p></div>";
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

/* ---------- theme ---------- */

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
  if (theme === "light") return t("shell.theme_light");
  if (theme === "dark") return t("shell.theme_dark");
  return t("shell.theme_system");
}

function applyTheme(theme, options) {
  const opts = options || {};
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
    button.title = t("shell.theme_value", { label: themeLabel(chosen) });
    button.setAttribute("aria-label", t("shell.theme_value", { label: themeLabel(chosen) }));
  }
  document.querySelectorAll("[data-theme-value]").forEach((option) => {
    option.setAttribute("aria-checked", option.dataset.themeValue === chosen ? "true" : "false");
  });
  if (!opts.quiet) workbenchUI.announce(t("shell.theme_changed", { label: themeLabel(chosen) }));
}

function mountThemeButton() {
  const button = document.getElementById("theme-btn");
  applyTheme(savedTheme(), { quiet: true });
  button.addEventListener("click", () => {
    const current = savedTheme();
    const list = document.createElement("div");
    list.className = "menu theme-menu";
    for (const [value, icon] of [
      ["system", "monitor"],
      ["light", "sun"],
      ["dark", "moon"],
    ]) {
      const option = document.createElement("button");
      option.type = "button";
      option.className = "menu-item theme-option";
      option.dataset.themeValue = value;
      option.setAttribute("role", "menuitemradio");
      option.setAttribute("aria-checked", value === current ? "true" : "false");
      option.innerHTML = workbenchUI.icon(icon) + "<span>" + workbenchUI.esc(themeLabel(value)) + "</span>" + workbenchUI.icon("check", "check-mark");
      option.addEventListener("click", () => {
        applyTheme(value);
        popover.close();
        button.focus();
      });
      list.appendChild(option);
    }
    const popover = workbenchUI.popover({
      anchor: button,
      content: list,
      role: "dialog",
      label: t("shell.theme"),
      align: "start",
      focusFirst: true,
    });
  });
}

/* ---------- language ---------- */

function languageLabel(locale) {
  return locale === "zh-CN" ? t("shell.lang_zh") : t("shell.lang_en");
}

function applyLanguageButton() {
  const button = document.getElementById("lang-btn");
  if (!button) return;
  button.innerHTML = workbenchUI.icon("globe");
  const label = t("shell.language_value", { label: languageLabel(workbenchI18n.getLocale()) });
  button.title = label;
  button.setAttribute("aria-label", label);
}

function mountLanguageButton() {
  const button = document.getElementById("lang-btn");
  if (!button) return;
  applyLanguageButton();
  button.addEventListener("click", () => {
    const current = workbenchI18n.getLocale();
    const list = document.createElement("div");
    list.className = "menu theme-menu";
    for (const value of ["zh-CN", "en"]) {
      const option = document.createElement("button");
      option.type = "button";
      option.className = "menu-item theme-option";
      option.dataset.localeValue = value;
      option.setAttribute("role", "menuitemradio");
      option.setAttribute("aria-checked", value === current ? "true" : "false");
      option.innerHTML =
        "<span>" +
        workbenchUI.esc(languageLabel(value)) +
        "</span>" +
        workbenchUI.icon("check", "check-mark");
      option.addEventListener("click", () => {
        workbenchI18n.setLocale(value);
        workbenchUI.announce(t("shell.language_changed", { label: languageLabel(value) }));
        popover.close();
        button.focus();
      });
      list.appendChild(option);
    }
    const popover = workbenchUI.popover({
      anchor: button,
      content: list,
      role: "dialog",
      label: t("shell.language"),
      align: "start",
      focusFirst: true,
    });
  });
}

function mountDataButton() {
  const button = document.getElementById("data-btn");
  button.innerHTML = workbenchUI.icon("database");
  button.addEventListener("click", () => {
    const content = document.createElement("div");
    content.className = "data-popover";
    content.innerHTML =
      '<p class="data-title">' +
      workbenchUI.esc(t("shell.data_title")) +
      "</p>" +
      '<p class="data-path mono">' +
      workbenchUI.esc(menuData.configPath || t("shell.data_unknown")) +
      "</p>" +
      '<p class="data-note">' +
      workbenchUI.esc(t("shell.data_note")) +
      "</p>" +
      '<button type="button" class="btn ghost small" id="data-copy">' +
      workbenchUI.icon("copy") +
      workbenchUI.esc(t("shell.data_copy")) +
      "</button>";
    const popover = workbenchUI.popover({
      anchor: button,
      content: content,
      role: "dialog",
      label: t("shell.data"),
      align: "start",
    });
    content.querySelector("#data-copy").addEventListener("click", async () => {
      const ok = await workbenchUI.copy(menuData.configPath || "");
      popover.close();
      workbenchUI.toast(ok ? t("shell.data_copied") : t("shell.data_copy_failed"), {
        tone: ok ? "success" : "danger",
      });
    });
  });
}

boot();
