/* 界面原语：图标、弹窗、气泡、提示、焦点管理。无依赖。 */
(function () {
  const UI = {};
  let uid = 0;

  UI.esc = function (text) {
    return String(text == null ? "" : text).replace(/[&<>"']/g, (char) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    }[char]));
  };

  UI.icon = function (name, className) {
    return '<svg class="icon ' + (className || "") + '" aria-hidden="true" focusable="false"><use href="#i-' + name + '"></use></svg>';
  };

  UI.focusables = function (root) {
    return Array.prototype.filter.call(
      root.querySelectorAll('a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])'),
      (el) => el.getClientRects().length > 0
    );
  };

  UI.announce = function (text) {
    const live = document.getElementById("live");
    if (!live) return;
    live.textContent = "";
    window.setTimeout(() => { live.textContent = text; }, 30);
  };

  UI.relTime = function (timestamp) {
    const i18n = window.workbenchI18n;
    const tr = function (key, args) {
      return i18n ? i18n.t(key, args) : key;
    };
    if (!timestamp) return tr("time.never");
    const diff = Date.now() - timestamp;
    if (diff < 45 * 1000) return tr("time.just_now");
    const minutes = Math.floor(diff / 60000);
    if (minutes < 60) return tr("time.minutes_ago", { n: minutes });
    const hours = Math.floor(minutes / 60);
    if (hours < 24) return tr("time.hours_ago", { n: hours });
    const locale = i18n ? i18n.getLocale() : "en";
    return new Date(timestamp).toLocaleDateString(locale === "zh-CN" ? "zh-CN" : "en", {
      month: "numeric",
      day: "numeric",
    });
  };

  UI.copy = async function (text) {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch (error) {}
    try {
      const area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "");
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      const ok = document.execCommand("copy");
      area.remove();
      return ok;
    } catch (error) {
      return false;
    }
  };

  UI.toast = function (text, options) {
    const opts = options || {};
    const tone = opts.tone || "success";
    const holder = document.getElementById("toasts");
    if (!holder) return { close: function () {} };
    const node = document.createElement("div");
    node.className = "toast tone-" + tone;
    node.setAttribute("role", tone === "danger" ? "alert" : "status");
    const icon = document.createElement("span");
    icon.className = "toast-icon";
    icon.innerHTML = UI.icon(tone === "danger" ? "alert" : "check");
    const body = document.createElement("span");
    body.className = "toast-text";
    body.textContent = text;
    node.append(icon, body);
    let actionButton = null;
    if (opts.action) {
      actionButton = document.createElement("button");
      actionButton.type = "button";
      actionButton.className = "toast-action";
      actionButton.textContent = opts.action.label;
      actionButton.addEventListener("click", () => {
        opts.action.onClick();
        close();
      });
      node.appendChild(actionButton);
    }
    const closeButton = document.createElement("button");
    closeButton.type = "button";
    closeButton.className = "icon-btn toast-close";
    closeButton.setAttribute("aria-label", window.workbenchI18n ? window.workbenchI18n.t("common.close_toast") : "Dismiss");
    closeButton.innerHTML = UI.icon("x");
    closeButton.addEventListener("click", close);
    node.appendChild(closeButton);
    holder.appendChild(node);
    const timeout = opts.timeout != null ? opts.timeout : tone === "danger" ? 0 : 4200;
    let timer = timeout ? window.setTimeout(close, timeout) : null;
    let closed = false;
    function close() {
      if (closed) return;
      closed = true;
      if (timer) window.clearTimeout(timer);
      node.classList.add("is-leaving");
      window.setTimeout(() => node.remove(), 140);
    }
    node.addEventListener("mouseenter", () => { if (timer) window.clearTimeout(timer); });
    node.addEventListener("mouseleave", () => { if (timeout && !closed) timer = window.setTimeout(close, 1800); });
    return { close: close };
  };

  UI.modal = function (options) {
    const opts = options || {};
    const previous = document.activeElement;
    const app = document.querySelector(".app");
    const id = "modal-title-" + (++uid);
    const overlay = document.createElement("div");
    overlay.className = "overlay";
    overlay.dataset.variant = opts.variant || "dialog";
    const modal = document.createElement("div");
    modal.className = "modal" + (opts.className ? " " + opts.className : "");
    modal.setAttribute("role", "dialog");
    modal.setAttribute("aria-modal", "true");
    modal.tabIndex = -1;
    if (opts.title) modal.setAttribute("aria-labelledby", id);
    if (opts.description) modal.setAttribute("aria-describedby", id + "-desc");

    const head = document.createElement("header");
    head.className = "modal-head";
    const title = document.createElement("h2");
    title.className = "modal-title";
    if (opts.title) title.id = id;
    title.textContent = opts.title || "";
    head.appendChild(title);
    if (opts.dismissible !== false) {
      const closeBtn = document.createElement("button");
      closeBtn.type = "button";
      closeBtn.className = "icon-btn";
      closeBtn.setAttribute("aria-label", window.workbenchI18n ? window.workbenchI18n.t("common.close") : "Close");
      closeBtn.innerHTML = UI.icon("x");
      closeBtn.addEventListener("click", () => close());
      head.appendChild(closeBtn);
    }

    const body = document.createElement("div");
    body.className = "modal-body";
    if (typeof opts.content === "string") body.innerHTML = opts.content;
    else if (opts.content) body.appendChild(opts.content);
    if (opts.description) {
      const note = document.createElement("p");
      note.className = "modal-desc";
      note.id = id + "-desc";
      note.textContent = opts.description;
      body.insertBefore(note, body.firstChild);
    }

    modal.append(head, body);
    let foot = null;
    if (opts.actions && opts.actions.length) {
      foot = document.createElement("footer");
      foot.className = "modal-foot";
      const note = document.createElement("p");
      note.className = "modal-foot-note";
      note.textContent = opts.note || "";
      const actions = document.createElement("div");
      actions.className = "modal-foot-actions";
      for (const action of opts.actions) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = action.className || "btn ghost";
        button.textContent = action.label;
        if (action.autofocus) button.dataset.autofocus = "";
        if (action.disabled) button.disabled = true;
        button.addEventListener("click", () => {
          if (action.onClick) action.onClick(close);
          else close();
        });
        actions.appendChild(button);
      }
      foot.append(note, actions);
      modal.appendChild(foot);
    }
    overlay.appendChild(modal);
    document.body.appendChild(overlay);

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    if (app) app.inert = true;

    function onKeyDown(event) {
      if (event.key === "Escape" && opts.dismissible !== false) {
        event.preventDefault();
        event.stopPropagation();
        close();
      }
    }
    function trapTab(event) {
      if (event.key !== "Tab") return;
      const list = UI.focusables(modal);
      if (!list.length) {
        event.preventDefault();
        modal.focus();
        return;
      }
      const first = list[0];
      const last = list[list.length - 1];
      if (event.shiftKey && (document.activeElement === first || document.activeElement === modal)) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
    modal.addEventListener("keydown", trapTab);
    document.addEventListener("keydown", onKeyDown, true);
    overlay.addEventListener("mousedown", (event) => {
      if (event.target === overlay && opts.dismissible !== false) close();
    });

    let closed = false;
    function close() {
      if (closed) return;
      closed = true;
      document.removeEventListener("keydown", onKeyDown, true);
      overlay.remove();
      document.body.style.overflow = previousOverflow;
      if (app) app.inert = false;
      if (previous && previous.focus && document.contains(previous)) {
        try { previous.focus(); } catch (error) {}
      }
      if (opts.onClose) opts.onClose();
    }

    requestAnimationFrame(() => {
      const target = modal.querySelector("[data-autofocus]") || UI.focusables(modal)[0] || modal;
      try { target.focus(); } catch (error) {}
      if (opts.onOpen) opts.onOpen({ modal: modal, body: body, close: close });
    });

    return { overlay: overlay, modal: modal, body: body, close: close };
  };

  UI.confirm = function (options) {
    const opts = options || {};
    return new Promise((resolve) => {
      let settled = false;
      const finish = (value) => {
        if (settled) return;
        settled = true;
        resolve(value);
      };
      const modal = UI.modal({
        title: opts.title,
        description: opts.description,
        content: opts.content,
        dismissible: true,
        actions: [
          {
            label: opts.cancelLabel || (window.workbenchI18n ? window.workbenchI18n.t("common.cancel") : "Cancel"),
            className: "btn ghost",
            autofocus: true,
            onClick: (close) => { finish(false); close(); },
          },
          {
            label: opts.confirmLabel || (window.workbenchI18n ? window.workbenchI18n.t("common.confirm") : "OK"),
            className: opts.danger ? "btn danger" : "btn primary",
            onClick: (close) => { finish(true); close(); },
          },
        ],
        onClose: () => finish(false),
      });
      if (opts.onOpen) opts.onOpen(modal);
    });
  };

  UI.popover = function (options) {
    const opts = options || {};
    const anchor = opts.anchor;
    const popover = document.createElement("div");
    popover.className = "popover" + (opts.className ? " " + opts.className : "");
    if (opts.label) popover.setAttribute("aria-label", opts.label);
    popover.setAttribute("role", opts.role || "dialog");
    if (typeof opts.content === "string") popover.innerHTML = opts.content;
    else if (opts.content) popover.appendChild(opts.content);
    document.body.appendChild(popover);

    function reposition() {
      const rect = anchor.getBoundingClientRect();
      const size = popover.getBoundingClientRect();
      let top = rect.bottom + 6;
      if (top + size.height > window.innerHeight - 8) top = Math.max(8, rect.top - size.height - 6);
      let left = opts.align === "end" ? rect.right - size.width : rect.left;
      left = Math.min(Math.max(8, left), window.innerWidth - size.width - 8);
      popover.style.top = Math.round(top) + "px";
      popover.style.left = Math.round(left) + "px";
    }
    reposition();

    let closed = false;
    function onPointerDown(event) {
      if (closed) return;
      if (popover.contains(event.target)) return;
      if (anchor && (anchor === event.target || anchor.contains(event.target))) return;
      close();
    }
    function onKeyDown(event) {
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        close();
        if (anchor && anchor.focus) anchor.focus();
      }
    }
    window.setTimeout(() => document.addEventListener("mousedown", onPointerDown), 0);
    document.addEventListener("keydown", onKeyDown, true);
    const onResize = () => close();
    const onScroll = (event) => {
      if (popover.contains(event.target)) return;
      close();
    };
    window.addEventListener("resize", onResize);
    window.addEventListener("scroll", onScroll, true);

    function close() {
      if (closed) return;
      closed = true;
      popover.remove();
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown, true);
      window.removeEventListener("resize", onResize);
      window.removeEventListener("scroll", onScroll, true);
      if (opts.onClose) opts.onClose();
    }

    if (opts.focusFirst) {
      requestAnimationFrame(() => {
        const first = UI.focusables(popover)[0];
        if (first) first.focus();
      });
    }
    return { el: popover, close: close, reposition: reposition };
  };

  UI.menu = function (options) {
    const opts = options || {};
    const list = document.createElement("div");
    list.className = "menu";
    let popover = null;
    for (const item of opts.items) {
      if (item.separator) {
        const sep = document.createElement("div");
        sep.className = "menu-sep";
        list.appendChild(sep);
        continue;
      }
      const button = document.createElement("button");
      button.type = "button";
      button.className = "menu-item" + (item.danger ? " danger" : "");
      button.setAttribute("role", "menuitem");
      if (item.disabled) button.disabled = true;
      button.innerHTML = (item.icon ? UI.icon(item.icon) : "") + "<span>" + UI.esc(item.label) + "</span>";
      button.addEventListener("click", () => {
        popover.close();
        if (item.onClick) item.onClick();
      });
      list.appendChild(button);
    }
    popover = UI.popover({ anchor: opts.anchor, content: list, align: opts.align || "end", role: "menu", label: opts.label, focusFirst: true });
    return popover;
  };

  window.workbenchUI = UI;
})();
