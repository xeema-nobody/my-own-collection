/* Vinted form recipe in the page (port of fetcher/fetcher/publisher/recipe.py; docs/vinted-sell-flow.md).
 * Steps never decide to continue past something odd: any surprise throws Guard and the run stops.
 * Nothing here solves or dismisses a CAPTCHA, login or dialog. Plain script: browser global MocRecipe or CommonJS. */
(function (root) {
  const TID = {
    photos: "add-photos-input", title: "title--input", description: "description--input",
    category: "catalog-select-dropdown-input", brand: "brand-select-dropdown-input",
    condition: "category-condition-single-list-input", price: "price-input--input", save: "upload-form-save-button",
  };
  const PARCEL_TID = { small: "1-package-size--cell", medium: "2-package-size--cell", large: "3-package-size--cell" };
  const BLOCK_URL = ["/member/login", "/member/signup", "/member/general/login", "/session", "/signup"];
  const BLOCK_TEXT = ["captcha", "verify you are human", "are you a robot", "unusual activity", "access denied", "datadome",
    "log in to continue", "log in or sign up"];
  const NOT_FOUND_TEXT = ["pagina niet gevonden", "page not found"];
  const ITEM_HREF = "a[href*='/items/']";

  class Guard extends Error { constructor(m) { super(m); this.name = "Guard"; } }
  class Mismatch extends Guard { constructor(m) { super(m); this.name = "Mismatch"; } }

  function centsToEuros(c) { return `${Math.floor(c / 100)}.${String(c % 100).padStart(2, "0")}`; }

  function parseCents(shown) {
    const m = /\d[\d.,]*/.exec(shown || "");
    if (!m) return null;
    let s = m[0].replace(/[.,]+$/, "");
    if (s.includes(",") && s.includes(".")) {
      s = s.lastIndexOf(",") > s.lastIndexOf(".") ? s.replace(/\./g, "").replace(",", ".") : s.replace(/,/g, "");
    } else s = s.replace(",", ".");
    const n = Math.round(parseFloat(s) * 100);
    return Number.isFinite(n) ? n : null;
  }

  const norm = (s) => String(s).replace(/\r\n/g, "\n").trim().split("\n").map((l) => l.trimEnd()).join("\n");
  const bodyText = (doc) => (doc.body && (doc.body.innerText ?? doc.body.textContent)) || "";
  const el = (doc, tid) => doc.querySelector(`[data-testid='${tid}']`);

  /** Vinted's "What do you think of our upload process?" rating modal: harmless, closes with one click outside it. */
  const isFeedbackModal = (d) => d.getAttribute("data-testid") === "feedback-modal" || !!d.querySelector("[data-testid='feedback-modal']") ||
    (/rate/i.test(d.innerText ?? d.textContent ?? "") && /upload process/i.test(d.innerText ?? d.textContent ?? ""));
  const clickedOutside = new WeakSet();
  /** One click on the backdrop (the dialog's parent; the body when it has none), then Escape. Once per modal element.
   * Returns true when a click was sent. Pointer events are dispatched on the backdrop itself so "target is the overlay" handlers fire. */
  function dismissFeedbackModal(doc) {
    const w = doc.defaultView;
    let sent = false;
    for (const d of doc.querySelectorAll("[role=dialog], [role=alertdialog], dialog[open], [data-testid='feedback-modal']")) {
      if (!isShown(d) || !isFeedbackModal(d) || clickedOutside.has(d)) continue;
      clickedOutside.add(d);
      const p = d.parentElement;
      const target = p && p !== doc.body && p !== doc.documentElement ? p : doc.body;
      for (const t of ["pointerdown", "mousedown", "pointerup", "mouseup", "click"])
        target.dispatchEvent(new w.MouseEvent(t, { bubbles: true, cancelable: true, clientX: 1, clientY: 1 }));
      doc.dispatchEvent(new w.KeyboardEvent("keydown", { key: "Escape", code: "Escape", bubbles: true }));
      sent = true;
    }
    return sent;
  }

  /** Throw Guard on login, CAPTCHA / bot check, 404 or any open dialog. env = {doc, path(), allowDialog?: [lowercase text],
   * allowNotFound?: true (only the 404 text check is skipped: republish verifies the old item is gone)} */
  function checkPage(env) {
    const path = env.path().toLowerCase();
    if (BLOCK_URL.some((b) => path.startsWith(b) || path.includes(b))) throw new Guard(`login or session page (${path})`);
    const low = bodyText(env.doc).toLowerCase();
    for (const w of BLOCK_TEXT) if (low.includes(w)) throw new Guard(`blocking page text: '${w}'`);
    if (!env.allowNotFound) for (const w of NOT_FOUND_TEXT) if (low.includes(w)) throw new Guard("page not found (404)");
    dismissFeedbackModal(env.doc);                         // the rating modal never fails a run
    const okText = env.allowDialog || [];                  // success dialogs expected at this step (never dismissed)
    const dlg = [...env.doc.querySelectorAll("[role=dialog], [role=alertdialog], dialog[open]")].find((d) =>
      isShown(d) && !isFeedbackModal(d) && !okText.some((w) => (d.innerText ?? d.textContent ?? "").toLowerCase().includes(w)));
    if (dlg) {
      const txt = (dlg.innerText ?? dlg.textContent ?? "").replace(/\s+/g, " ").trim().slice(0, 80);
      throw new Guard(`unexpected dialog open: <${dlg.tagName.toLowerCase()} testid=${dlg.getAttribute("data-testid") || "-"}> "${txt}"`);
    }
  }

  /** Shown to the user: no hidden / aria-hidden / display:none / visibility:hidden / opacity 0 on it or an ancestor. */
  function isShown(e) {
    const w = e.ownerDocument.defaultView;
    for (let n = e; n && n.nodeType === 1; n = n.parentElement) {
      if (n.hidden || n.getAttribute("aria-hidden") === "true") return false;
      const st = w.getComputedStyle(n);
      if (st.display === "none" || st.visibility === "hidden" || st.opacity === "0") return false;
    }
    return true;
  }

  function readValue(doc, tid) {
    const e = el(doc, tid);
    if (!e) return "";
    return "value" in e && e.tagName !== "BUTTON" && e.tagName !== "LI" ? e.value : (e.innerText ?? e.textContent ?? "").trim();
  }

  /** Set an input's value the way a user typing does, so React sees it (native setter + input events). */
  function setNative(e, v) {
    const proto = e.tagName === "TEXTAREA" ? e.ownerDocument.defaultView.HTMLTextAreaElement.prototype : e.ownerDocument.defaultView.HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, "value").set.call(e, v);
    e.dispatchEvent(new e.ownerDocument.defaultView.Event("input", { bubbles: true }));
  }

  async function typeInto(env, tid, value) {
    const e = el(env.doc, tid);
    if (!e) throw new Guard(`field missing: ${tid}`);
    e.focus();
    setNative(e, "");
    let cur = "";
    for (let i = 0; i < value.length; i += 4) {          // small chunks with a tiny delay, like fast typing
      cur += value.slice(i, i + 4);
      setNative(e, cur);
      if (env.tick) await env.tick();
    }
    e.dispatchEvent(new e.ownerDocument.defaultView.Event("change", { bubbles: true }));
    e.blur();
  }

  function clickTid(env, tid) {
    const e = el(env.doc, tid);
    if (!e) throw new Guard(`control missing: ${tid}`);
    e.click();
  }

  /** Click the option whose own text is exactly `text`. False when absent. */
  function clickOption(doc, text) {
    const want = text.trim().toLowerCase();
    const hits = [...doc.body.querySelectorAll("*")].filter((n) => !n.children.length && n.textContent.trim().toLowerCase() === want);
    if (!hits.length) return false;
    hits[0].click();
    return true;
  }

  /** files = [{name, type, bytes: Uint8Array}] -> add-photos input via DataTransfer. */
  function setPhotos(env, files) {
    const input = el(env.doc, TID.photos);
    if (!input) throw new Guard("photo input missing");
    const w = env.doc.defaultView;
    const dt = new w.DataTransfer();
    for (const f of files) dt.items.add(new w.File([f.bytes], f.name, { type: f.type || "image/jpeg" }));
    input.files = dt.files;
    input.dispatchEvent(new w.Event("change", { bubbles: true }));
  }

  function readBack(doc, p, create) {
    if (readValue(doc, TID.title).trim() !== p.title.trim()) throw new Mismatch("title differs after typing");
    if (norm(readValue(doc, TID.description)) !== norm(p.description)) throw new Mismatch("description differs after typing");
    if (parseCents(readValue(doc, TID.price)) !== p.price) throw new Mismatch("price differs after typing");
    if (create && !readValue(doc, TID.condition).toLowerCase().includes(p.condition.toLowerCase())) throw new Mismatch("condition differs");
  }

  /** Fill the open create/edit page from the claimed queue entry d. env = {doc, path(), pause(sec?), tick(), loadPhotos(d)} */
  async function fillForm(env, d) {
    const p = d.payload, create = d.mode === "create";
    checkPage(env);
    if (create && d.files && d.files.length) {
      setPhotos(env, await env.loadPhotos(d));
      await env.pause(2.0);
      checkPage(env);
    }
    await typeInto(env, TID.title, p.title);
    await env.pause();
    await typeInto(env, TID.description, p.description);
    await env.pause();
    checkPage(env);
    if (create) {
      await env.pause(1.5);                                // Vinted auto-fills category + brand from the title
      for (const [key, want] of [["category", (p.category || "Single trading cards").toLowerCase()], ["brand", "pok"]]) {
        if (!readValue(env.doc, TID[key]).toLowerCase().includes(want)) throw new Guard(`${key} not auto-filled as expected`);
      }
      clickTid(env, TID.condition);
      await env.pause();
      if (!clickOption(env.doc, p.condition)) throw new Guard(`condition option '${p.condition}' not found`);
      await env.pause();
      checkPage(env);                                      // 'Item must be unused' dialog lands here
      clickTid(env, PARCEL_TID[p.parcel]);
      await env.pause();
    }
    await typeInto(env, TID.price, centsToEuros(p.price));
    await env.pause();
    checkPage(env);
    readBack(env.doc, p, create);
  }

  const OVERLAY = "a[data-testid$='--overlay-link']";
  const itemId = (href) => { const m = /\/items\/(\d+)/.exec(href || ""); return m ? m[1] : null; };
  const bigger = (a, b) => (a.length !== b.length ? a.length > b.length : a > b);   // numeric compare of id strings, no precision loss

  /** On the member profile page: href of the newest item card whose id is not in knownIds (ids of listings the queue already
   * knows), or null. Cards are empty overlay links (bare /items/<id> href, no title), so the title cannot be matched:
   * the newest listing has the highest id; the caller verifies the item page title before reporting. */
  function findItemLink(doc, knownIds) {
    const known = new Set([...(knownIds || [])].map(String));
    let links = [...doc.querySelectorAll(OVERLAY)];
    if (!links.some((a) => itemId(a.href || a.getAttribute("href")))) links = [...doc.querySelectorAll(ITEM_HREF)];
    let best = null, bestId = null;
    for (const a of links) {
      const href = a.href || a.getAttribute("href");
      const id = itemId(href);
      if (!id || known.has(id)) continue;
      if (bestId === null || bigger(id, bestId)) { best = href; bestId = id; }
    }
    return best;
  }

  /** One-line summary of what the profile page holds, for the "not found" failure: overlay-link count, /items/ link count,
   * first 5 item ids found, number of ids the queue already knows. hrefs may be relative (/items/<id>). */
  function describeProfile(doc, known) {
    const overlay = doc.querySelectorAll(OVERLAY).length;
    const links = [...doc.querySelectorAll(ITEM_HREF)];
    const ids = links.map((a) => itemId(a.href || a.getAttribute("href"))).filter(Boolean);
    return `overlay=${overlay} items=${links.length} ids=[${ids.slice(0, 5).join(",")}] known=${new Set([...(known || [])].map(String)).size}`;
  }

  /** Vinted's own validation messages on the open form (invalid fields, error texts), for the failure banner. Empty when none found. */
  function formErrors(doc) {
    const out = [];
    const add = (t) => { t = String(t || "").replace(/\s+/g, " ").trim(); if (t && t.length < 200 && !out.includes(t)) out.push(t); };
    for (const e of doc.querySelectorAll("[aria-invalid='true']")) {
      const id = e.getAttribute("aria-describedby");
      const d = id && doc.getElementById(id);
      add(d ? d.textContent : "");
      if (!d) add(`${e.getAttribute("data-testid") || e.name || "a field"} is invalid`);
    }
    for (const e of doc.querySelectorAll("[data-testid*='error'], [class*='Text__error'], [role='alert']")) add(e.innerText ?? e.textContent);
    return out.slice(0, 4);
  }

  // --- Republish (Step 21): delete the old item. Built on visible text (the markup was not captured, docs/vinted-republish.md 21A).
  // An in-place price / text update is not an upload: short gap, not counted in the daily cap (v0.5.0).
  const UPDATE_GAP_S = [10, 13], UPLOAD_GAP_S = [90, 135];
  const gapMs = (mode, r = Math.random()) => { const [a, b] = mode === "update" ? UPDATE_GAP_S : UPLOAD_GAP_S; return Math.round((a + r * (b - a)) * 1000); };
  const countsInCap = (mode) => mode !== "update";
  const GONE_WAIT_S = [20, 30], GONE_RECHECK_S = 15, GONE_MAX_RECHECKS = 2;
  const textOf = (e) => (e.innerText ?? e.textContent ?? "").replace(/\s+/g, " ").trim();
  const inDialog = (e) => !!e.closest("[role=dialog], [role=alertdialog], dialog");
  const DLG = "[role=dialog], [role=alertdialog], dialog[open]";
  const buttonsOf = (root) => [...root.querySelectorAll("button, [role=button], a[role=button]")];
  const itemPathId = (path) => { const m = /^\/items\/(\d+)(?:[-/]|$)/.exec(String(path || "").split("?")[0]); return m ? m[1] : null; };

  /** Short description of an element for a failure banner (tag, test id, classes, visible text). */
  const describeEl = (e) => e ? `<${e.tagName.toLowerCase()} data-testid=${e.getAttribute("data-testid")} class="${String(e.className).slice(0, 60)}"> "${textOf(e).slice(0, 30)}"` : "none";

  /** The owner's Delete button on the item page: exact visible text "Delete", shown, not inside a dialog. Guard when missing. */
  function findDeleteButton(doc) {
    const hit = buttonsOf(doc).find((b) => textOf(b).toLowerCase() === "delete" && !inDialog(b) && isShown(b));
    if (!hit) throw new Guard("not your item page / Delete button not found");
    return hit;
  }

  /** Safety before Delete: path is /items/<wantId>..., an "Edit listing" owner action and the Delete button exist. Returns the button. */
  function checkOwnerItemPage(doc, path, wantId) {
    if (itemPathId(path) !== String(wantId)) throw new Guard(`not the item page of the stored link (${path})`);
    const edit = [...doc.querySelectorAll("a, button, [role=button]")].some((e) => textOf(e).toLowerCase().includes("edit listing") && isShown(e));
    if (!edit) throw new Guard("not your item page: 'Edit listing' not found");
    return findDeleteButton(doc);
  }

  /** Modal without a dialog role: a shown "Delete" button inside the smallest ancestor that is short, says "delete item" + "not sold"
   * and also holds a "Cancel" button. The owner's page-level Delete never qualifies (its ancestors are long and have no Cancel). */
  function looseDeleteModal(doc) {
    let best = null, bestLen = Infinity;
    for (const b of buttonsOf(doc)) {
      if (textOf(b).toLowerCase() !== "delete" || !isShown(b)) continue;
      let n = b.parentElement;
      for (let up = 0; n && up < 8; up++, n = n.parentElement) {
        const t = textOf(n).toLowerCase();
        if (t.length > 300) break;
        if (t.includes("delete item") && t.includes("not sold") && buttonsOf(n).some((x) => textOf(x).toLowerCase() === "cancel")) {
          if (t.length < bestLen) { best = b; bestLen = t.length; }   // the smallest container is the modal itself, not a page wrapper
          break;
        }
      }
    }
    return best;
  }

  /** The open "Delete item?" modal: text must contain "delete item" and "not sold"; returns its Delete button (never Cancel). */
  function confirmDeleteDialog(doc) {
    // Vinted's own test ids (markup captured live 2026-12-09): the modal and its Delete button; the text check still applies.
    const m = doc.querySelector("[data-testid='item-delete-modal']");
    if (m && isShown(m)) {
      const t = textOf(m).toLowerCase();
      const b = m.querySelector("[data-testid='item-delete-confirmation-button']");
      if (t.includes("delete item") && t.includes("not sold") && b && textOf(b).toLowerCase() === "delete") return b;
    }
    const dlgs = [...doc.querySelectorAll(DLG)].filter(isShown);
    if (!dlgs.length) {
      // Vinted's modal is not always marked role=dialog (live 2026-12-09: it opened but was not found): fall back to its text.
      const hit = looseDeleteModal(doc);
      if (hit) return hit;
      throw new Guard("delete confirmation dialog did not open");
    }
    const dlg = dlgs.find((d) => { const t = textOf(d).toLowerCase(); return t.includes("delete item") && t.includes("not sold"); });
    if (!dlg) throw new Guard(`unexpected dialog after Delete: "${textOf(dlgs[0]).slice(0, 80)}"`);
    const btn = buttonsOf(dlg).find((b) => textOf(b).toLowerCase() === "delete");
    if (!btn) throw new Guard("Delete button not found in the confirmation dialog");
    return btn;
  }

  /** True when the old item is gone: 404 text, path no longer /items/<id>, or no item h1. False while the item page shows. */
  function isItemGone(doc, path, itemId) {
    if (itemPathId(path) !== String(itemId)) return true;
    const low = bodyText(doc).toLowerCase();
    if (NOT_FOUND_TEXT.some((w) => low.includes(w))) return true;
    return !doc.querySelector("h1");
  }

  /** The item page finished rendering for a verdict: item h1 shown, 404 text shown, or the path left /items/<id>. */
  function itemSettled(doc, path, itemId) {
    if (itemPathId(path) !== String(itemId)) return true;
    const low = bodyText(doc).toLowerCase();
    return !!doc.querySelector("h1") || NOT_FOUND_TEXT.some((w) => low.includes(w));
  }

  /** Numeric item ids in a list of urls (published / failed queue entries). */
  function idsOf(urls) { return (urls || []).map(itemId).filter(Boolean); }

  /** Item page must show exactly the title that was uploaded (trim, case-insensitive), else Guard. */
  function checkItemTitle(shown, want) {
    if (String(shown || "").trim().toLowerCase() !== String(want || "").trim().toLowerCase())
      throw new Guard("item on profile is not the one uploaded");
  }

  /** Canonical item url of the open item page: link[rel=canonical], else the location without query / hash. */
  function itemUrl(doc, loc) {
    const c = doc.querySelector("link[rel='canonical']");
    const href = c && c.getAttribute("href");
    return (href || loc).split("?")[0].split("#")[0];
  }

  /** A stored run blocks a new start only while its tab still exists, on vinted.nl, and is another tab than the asker. */
  function isLiveRun(run, tab, askerTab) {
    if (!run || run.tab == null || run.tab === askerTab) return false;
    return !!tab && /^https:\/\/([^/]+\.)?vinted\.nl(\/|$)/.test(String(tab.url || ""));
  }

  /** Daily upload cap: `max` null / 0 / not a positive integer = no limit (there is no upper bound). */
  function parseCap(v) {
    const n = Number(String(v == null ? "" : v).trim());
    return Number.isInteger(n) && n > 0 ? n : null;
  }
  const capReached = (n, max) => max != null && n >= max;

  const api = { isFeedbackModal, dismissFeedbackModal, UPDATE_GAP_S, UPLOAD_GAP_S, gapMs, countsInCap, GONE_WAIT_S, GONE_RECHECK_S, GONE_MAX_RECHECKS, itemPathId, findDeleteButton, checkOwnerItemPage, confirmDeleteDialog, describeEl, isItemGone, itemSettled, itemId, isLiveRun, parseCap, capReached, TID, PARCEL_TID, ITEM_HREF, Guard, Mismatch, centsToEuros, parseCents, checkPage, readValue, typeInto, clickOption,
    setPhotos, readBack, fillForm, findItemLink, describeProfile, formErrors, idsOf, checkItemTitle, itemUrl };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.MocRecipe = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
