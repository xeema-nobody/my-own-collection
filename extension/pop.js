/* Content script on psacard.com/pop: works the app's population queue in your own logged-in tab, one page at a time.
 * Start: Settings > Prices > "Fetch PSA population" opens https://www.psacard.com/pop/...#moc-pop. The script claims the next page
 * from the app, waits for the report table, posts the table HTML (the backend parses it), waits >= 3 s and goes on.
 * Any login / challenge page stops the run and says so. It never types credentials and never solves a challenge. */
(function () {
  const P = globalThis.MocPop;
  const bg = (msg) => chrome.runtime.sendMessage(msg);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const rand = (a, b) => a + Math.random() * (b - a);
  const VERSION = chrome.runtime.getManifest().version;
  const fire = (el, type) => el.dispatchEvent(type === "keyup" ? new KeyboardEvent("keyup", { bubbles: true }) : new Event(type, { bubbles: true }));
  const api = (method, path, json) => bg({ t: "api", method, path, json });

  function banner(text, kind, onStop) {
    let b = document.getElementById("moc-pop-banner");
    if (!b) {
      b = document.createElement("div");
      b.id = "moc-pop-banner";
      b.style.cssText = "position:fixed;top:0;left:0;right:0;z-index:2147483647;padding:8px 12px;font:13px system-ui;display:flex;gap:12px;align-items:center";
      document.documentElement.appendChild(b);
    }
    b.style.background = kind === "error" ? "#b3261e" : kind === "done" ? "#1b6e3c" : "#1d3557";
    b.style.color = "#fff";
    b.textContent = `my-own-collection v${VERSION}: ` + text;
    if (onStop) {
      const x = document.createElement("button");
      x.textContent = "Stop";
      x.onclick = onStop;
      b.appendChild(x);
    }
  }

  async function finish(text, kind) {
    await bg({ t: "popStop" });
    banner(text, kind || "done");
    if (kind === "error") await bg({ t: "badge", text: "!" });
  }

  async function stopByUser() {
    await api("POST", "/api/admin/pop-fetch/control", { action: "cancel" });
    await finish("stopped by you, the queue was dropped", "error");
  }

  const bodyText = () => (document.body && (document.body.innerText || document.body.textContent)) || "";

  async function waitRows(kind) {
    for (let w = 0; w < 45; w++) {        // Cloudflare check ~10 s, then DataTables renders
      const why = P.blockReason(location, document.title, bodyText());
      if (why) throw new P.Guard(why);
      if (P.hasRows(document, kind)) return;
      await sleep(1000);
    }
    throw new P.Guard(`the ${kind} table did not appear (wrong page?)`);
  }

  async function prepare(kind) {
    if (kind === "year") P.filterPokemon(document, fire);
    if (kind === "year" || kind === "set") {
      P.expandRows(document, kind, fire);
      for (let w = 0; w < 10 && !P.allShown(document, kind); w++) await sleep(500);
      if (!P.allShown(document, kind)) throw new P.Guard("could not show all rows of the table");
    }
  }

  async function handle(item) {
    banner(`reading ${item.kind} page${item.set_id ? " " + item.set_id : ""}`, "info", stopByUser);
    await bg({ t: "badge", text: "pop" });
    await waitRows(item.kind);
    await prepare(item.kind);
    const html = P.payload(document, item.kind);
    if (!html) throw new P.Guard("nothing to send (table missing)");
    const r = await api("POST", `/api/pop/queue/${item.id}/page`, { html, final_url: location.href, title: document.title });
    if (r.status !== 200) throw new P.Guard(`app answered ${r.status} for the page (is it running on :8100?)`);
    if (r.body && r.body.stopped) return finish(r.body.reason, "error");
    return next(item);
  }

  async function next(prev) {
    const gap = rand(3, 5);
    banner(`${prev.kind} page sent, next in ${Math.round(gap)} s`, "info", stopByUser);
    await sleep(gap * 1000);
    const r = await api("POST", "/api/pop/queue/next");
    if (r.status !== 200) throw new P.Guard(`app answered ${r.status} on claim`);
    if (!r.body) return finish("population done: see Settings > Prices in the app", "done");
    return go(r.body);
  }

  async function go(item) {
    await bg({ t: "popSave", item });
    if (!P.sameTarget(item.url, location.href)) { location.href = item.url; return; }   // main() runs again on the new page
    return handle(item);
  }

  async function main() {
    if (location.hash !== "#moc-pop") return;
    const lock = await bg({ t: "popStart" });
    if (lock && lock.busy) {
      banner("A population run is already working in another tab; this tab closes.", "info");
      await sleep(3000);
      await bg({ t: "closeTab" });
      return;
    }
    try {
      let st = await bg({ t: "popState" });
      let item = st && st.item;
      if (!item) {
        const r = await api("POST", "/api/pop/queue/next");
        if (r.status !== 200) throw new P.Guard(`app answered ${r.status} on claim (is it running on :8100?)`);
        if (!r.body) return finish("nothing queued: start it from Settings > Prices in the app", "done");
        item = r.body;
      }
      await go(item);
    } catch (e) {
      const st = await bg({ t: "popState" });
      const item = st && st.item;
      const msg = e && e.name === "Guard" ? e.message : "unexpected error: " + (e && e.message);
      if (item) await api("POST", `/api/pop/queue/${item.id}/fail`, { reason: msg, blocked: /login|challenge|blocking/.test(msg) });
      await finish(msg, "error");
    }
  }

  main();
})();
