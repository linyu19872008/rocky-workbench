/* Locale resolve + t(). Catalogs come from locales.js. */
(function () {
  const STORAGE_KEY = "workbench-locale";
  const catalogs = window.workbenchLocales || {};

  function detectBrowserLocale() {
    const list = [];
    if (typeof navigator !== "undefined") {
      if (navigator.languages) list.push.apply(list, navigator.languages);
      if (navigator.language) list.push(navigator.language);
    }
    for (let i = 0; i < list.length; i += 1) {
      if (String(list[i] || "").toLowerCase().indexOf("zh") === 0) return "zh-CN";
    }
    return "en";
  }

  function readSaved() {
    try {
      const value = localStorage.getItem(STORAGE_KEY);
      if (value === "en" || value === "zh-CN") return value;
    } catch (error) {}
    return null;
  }

  let locale = readSaved() || detectBrowserLocale();

  function applyDocumentLang() {
    if (document.documentElement) document.documentElement.lang = locale;
  }

  function t(key, args) {
    const table = catalogs[locale] || catalogs.en || {};
    const fallback = catalogs.en || {};
    let text = table[key];
    if (text == null || text === "") text = fallback[key];
    if (text == null || text === "") text = key;
    if (args) {
      text = String(text).replace(/\{(\w+)\}/g, function (_, name) {
        return args[name] != null ? String(args[name]) : "";
      });
    }
    return text;
  }

  function hasKey(key) {
    const table = catalogs[locale] || {};
    const fallback = catalogs.en || {};
    return Boolean((table[key] != null && table[key] !== "") || (fallback[key] != null && fallback[key] !== ""));
  }

  function formatDetail(row) {
    if (!row) return "";
    const code = row.detail_code;
    if (code) {
      const key = "detail." + code;
      if (hasKey(key)) return t(key, row.detail_args || {});
    }
    return row.detail || "";
  }

  function formatTarget(row) {
    if (!row) return "";
    if (row.branch === "stay" || row.target === "keep current") return t("repos.keep_current");
    return row.target || row.branch || "";
  }

  function setLocale(next) {
    const chosen = next === "zh-CN" ? "zh-CN" : "en";
    locale = chosen;
    try {
      localStorage.setItem(STORAGE_KEY, chosen);
    } catch (error) {}
    applyDocumentLang();
    window.dispatchEvent(new CustomEvent("workbench-localechange", { detail: { locale: chosen } }));
  }

  function getLocale() {
    return locale;
  }

  applyDocumentLang();

  window.workbenchI18n = {
    t: t,
    setLocale: setLocale,
    getLocale: getLocale,
    formatDetail: formatDetail,
    formatTarget: formatTarget,
    hasKey: hasKey,
    detectBrowserLocale: detectBrowserLocale
  };
})();
