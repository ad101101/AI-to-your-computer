// Runs inside the page when Steward asks: finds the boxes and buttons, fills a box, presses a button.
// It never submits anything by itself, and it never touches password or bank card boxes.
globalThis.__steward ??= (() => {
  let found = new Map(); // number -> element, from the latest scan
  let next = 1;

  const tidy = (s, max = 80) => (s || "").replace(/[\u200b-\u200f\u202a-\u202e\u2066-\u2069]/g, "")
    .replace(/\s+/g, " ").trim().slice(0, max);
  const squash = (s) => (s || "").replace(/\s+/g, "");

  function* everything(root) { // every element, including inside web components
    for (const el of root.querySelectorAll("*")) {
      yield el;
      const shadow = chrome.dom?.openOrClosedShadowRoot && el instanceof HTMLElement
        ? chrome.dom.openOrClosedShadowRoot(el) : el.shadowRoot;
      if (shadow) yield* everything(shadow);
    }
  }

  function visible(el) {
    if (!el.checkVisibility({ visibilityProperty: true }) || el.closest("[aria-hidden=true],[inert]")) return false;
    const r = el.getBoundingClientRect();
    // Boxes parked off the page's edge are traps for robots: leave them alone.
    return r.width > 1 && r.height > 1 && r.right + scrollX > 0 && r.bottom + scrollY > 0;
  }

  function label(el) {
    const ids = (el.getAttribute("aria-labelledby") || "").split(/\s+/).filter(Boolean);
    const named = tidy(ids.map((id) => el.getRootNode().getElementById?.(id)?.innerText || "").join(" "));
    if (named) return named;
    if (tidy(el.getAttribute("aria-label"))) return tidy(el.getAttribute("aria-label"));
    const tags = [...(el.labels || [])].map((l) => { // the label's words, without a dropdown's options
      const copy = l.cloneNode(true);
      copy.querySelectorAll("select,textarea,button,script,style").forEach((x) => x.remove());
      return copy.textContent;
    }).join(" ");
    if (tidy(tags)) return tidy(tags);
    return tidy(el.getAttribute("placeholder") || el.getAttribute("aria-placeholder")
      || el.getAttribute("data-placeholder") || el.getAttribute("title") || el.getAttribute("name")
      || el.previousElementSibling?.innerText || el.id);
  }

  const buttonLabel = (el) => tidy(el.getAttribute("aria-label") || el.innerText || el.value
    || el.getAttribute("title") || el.getAttribute("data-tooltip") || el.querySelector("img[alt]")?.alt, 60);

  function group(el) { // the question a radio button or tick box belongs to
    const g = el.closest("fieldset,[role=radiogroup],[role=group]");
    return g ? tidy(g.querySelector("legend")?.innerText || label(g)) : "";
  }

  function kind(el) {
    const tag = el.tagName, role = el.getAttribute("role");
    if (tag === "TEXTAREA") return "long text";
    if (tag === "SELECT") return "choice";
    if (tag === "INPUT") {
      const t = el.type;
      if (["hidden", "submit", "button", "image", "reset", "file"].includes(t)) return null;
      return t === "checkbox" || t === "radio" ? t : t === "text" ? "text" : t;
    }
    if (el.isContentEditable && !el.parentElement?.isContentEditable) return "long text";
    if (role === "radio" || role === "checkbox" || role === "switch") {
      return el.closest("[role=row],[role=grid],tr") ? null : role === "radio" ? "radio" : "checkbox";
    }
    return null;
  }

  function isPrivate(el) { // passwords, codes, bank cards: you type those yourself
    if (el.type === "password") return true;
    if (/password|one-time-code|\bcc-/i.test(el.getAttribute("autocomplete") || "")) return true;
    const names = [label(el), el.name, el.id].join(" ").replace(/([a-z])([A-Z])/g, "$1 $2").replace(/[_-]/g, " ");
    return /pass ?(word|code|phrase)|card ?(number|no\b|num)|\b(cvv|cvc|csc|cv2|iban|ssn|pin|otp)\b|security code|social security|sort code|routing number|account number|(verification|2fa) code/i.test(names);
  }

  const isButton = (el) => el.tagName === "BUTTON" || (el.tagName === "INPUT" && ["submit", "button", "image"].includes(el.type))
    || ["button", "option", "combobox", "listbox"].includes(el.getAttribute("role"));
  const off = (el) => el.disabled || el.readOnly || el.getAttribute("aria-disabled") === "true" || el.getAttribute("aria-readonly") === "true";
  const isSlate = (el) => el.hasAttribute("data-slate-editor"); // the kind of box Twitch's chat uses
  function text(el) {
    if ("value" in el && el.tagName !== "BUTTON") return el.value;
    let t = el.innerText || "";
    // An empty box of this kind holds its grey hint and an invisible character: neither is your writing.
    for (const hint of isSlate(el) ? el.querySelectorAll("[data-slate-placeholder]") : []) t = t.replace(hint.innerText, "");
    return t.replace(/[\u200b\ufeff]/g, "");
  }
  const ticked = (el) => "checked" in el ? el.checked : el.getAttribute("aria-checked") === "true";
  const get = (n) => { const el = found.get(n); return el?.isConnected ? el : null; };

  function scan() {
    found = new Map();
    if (window !== top && (innerWidth < 60 || innerHeight < 20)) return null;
    const fields = [], buttons = [];
    let skipped = 0;
    for (const el of everything(document)) {
      const k = kind(el);
      if (!k && !isButton(el)) continue;
      if (off(el) || !visible(el)) continue;
      if (k) {
        if (isPrivate(el)) { skipped++; continue; }
        const f = { ref: next, kind: k, label: label(el), group: k === "radio" || k === "checkbox" ? group(el) : "",
          mark: el.getAttribute("data-a-target") || "" };
        if (k === "radio" || k === "checkbox") f.ticked = ticked(el);
        else if (k === "choice") f.options = [...el.options].slice(0, 25).map((o) => tidy(o.text, 40));
        else f.has_text = !!text(el).trim();
        fields.push(f);
      } else {
        const l = buttonLabel(el) || label(el);
        if (!l) continue;
        // Buttons beside a box matter most, e.g. Send rather than the site's menus.
        const near = !!el.closest("form,[role=dialog],dialog") || el.type === "submit" || el.getAttribute("role") === "option";
        buttons.push({ ref: next, label: l, near, mark: el.getAttribute("data-a-target") || "" });
      }
      found.set(next++, el);
    }
    return { site: location.hostname, fields, buttons, skipped };
  }

  async function insert(el, value, keep) {
    el.scrollIntoView({ block: "center" });
    el.focus();
    const box = "value" in el;
    if (box) {
      el.select();
      if (keep) el.setSelectionRange(0, 0);
    } else {
      const range = document.createRange();
      range.selectNodeContents(el);
      if (keep) range.collapse(true);
      const s = getSelection();
      s.removeAllRanges();
      s.addRange(range);
    }
    await new Promise((r) => setTimeout(r, !box && isSlate(el) ? 250 : 60)); // some editors notice the selection a moment later
    if (!box && (value.includes("\n") || isSlate(el))) {
      // Fancy editors (social media posts, chat apps) lose lines or miss words when typed at, but handle a paste well.
      const data = new DataTransfer();
      data.setData("text/plain", value);
      const handled = !el.dispatchEvent(new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true }));
      if (handled) {
        await new Promise((r) => setTimeout(r, 150));
        if (squash(text(el)).includes(squash(value))) return;
      }
    }
    // This is the same path as real typing, so sites notice it and Ctrl+Z undoes it.
    document.execCommand("insertText", false, value);
  }

  async function fill(n, value, replace) {
    const el = get(n);
    if (!el) return { gone: true };
    if (off(el) || !visible(el)) return { problem: "that box can't be filled in right now" };
    if (isPrivate(el)) return { problem: "that is a private box (password or card), which the user must fill in" };
    const k = kind(el);

    if (k === "radio" || k === "checkbox") {
      const want = k === "radio" || !/^(no|off|false|untick|uncheck|0)$/i.test(value.trim());
      if (ticked(el) !== want) el.click();
      await new Promise((r) => setTimeout(r, 100));
      return ticked(el) === want ? { ok: true } : { problem: "it didn't change" };
    }
    if (k === "choice") {
      const v = value.trim().toLowerCase(), all = [...el.options].filter((o) => !o.disabled);
      const name = (o) => tidy(o.text, 200).toLowerCase();
      const hit = all.find((o) => name(o) === v) || all.find((o) => v && name(o).startsWith(v))
        || all.find((o) => v && name(o).includes(v));
      if (!hit) return { problem: "no such option" };
      hit.selected = true;
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
      return { ok: true };
    }

    const long = k === "long text", box = "value" in el;
    if (!long) value = value.replace(/\s*[\r\n]+\s*/g, " ");
    // Never wipe a draft or an email signature unless told to: the new text goes above it.
    const keep = long && !replace && !!text(el).trim();
    if (keep) value += "\n\n";
    const plain = !box || ["text", "search", "url", "tel", "email", "textarea"].includes(el.type);
    if (plain) await insert(el, value, keep);
    if (box && !plain) { // dates, numbers, sliders
      el.focus();
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(el, value);
      el.dispatchEvent(new Event("input", { bubbles: true }));
    }
    await new Promise((r) => setTimeout(r, 120));
    const ok = squash(text(el)).includes(squash(value));
    const now = tidy(text(el));
    if (box) el.dispatchEvent(new Event("change", { bubbles: true }));
    if (!long) el.blur(); // lets email sites turn an address into a recipient
    if (ok) return { ok: true, kept: keep };
    return { problem: now ? "the box changed or shortened the text" : "the text didn't stay in the box" };
  }

  function peek(n) {
    const el = get(n);
    if (!el || !visible(el)) return { gone: true };
    const role = el.getAttribute("role");
    let draft = false;
    for (const e of everything(document)) {
      if (kind(e) === "long text" && visible(e) && text(e).trim()) { draft = true; break; }
    }
    return { label: buttonLabel(el) || label(el), draft, picker: ["option", "combobox", "listbox"].includes(role), off: off(el) };
  }

  function press(n, expected) {
    const el = get(n);
    if (!el || !visible(el)) return { gone: true };
    if ((buttonLabel(el) || label(el)) !== expected) return { gone: true }; // it changed since you said yes
    el.scrollIntoView({ block: "center" });
    // Some sites (Gmail too) listen for the mouse going down and up, not just the click.
    const r = el.getBoundingClientRect();
    const at = { bubbles: true, cancelable: true, composed: true, view: window, button: 0,
      clientX: r.x + r.width / 2, clientY: r.y + r.height / 2 };
    el.dispatchEvent(new PointerEvent("pointerdown", { ...at, pointerType: "mouse", isPrimary: true }));
    el.dispatchEvent(new MouseEvent("mousedown", at));
    el.focus?.();
    el.dispatchEvent(new PointerEvent("pointerup", { ...at, pointerType: "mouse", isPrimary: true }));
    el.dispatchEvent(new MouseEvent("mouseup", at));
    // Answer first: the click may leave this page.
    setTimeout(() => el.click(), 50);
    return { ok: true };
  }

  return { scan, fill, peek, press };
})();
