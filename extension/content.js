/* Content script on vinted.nl: works the app's publish queue one item at a time in the user's own tab.
 * Start: the app opens https://www.vinted.nl/items/new#moc-publish. Dry-run (default, popup) fills + reads back,
 * never clicks Upload and releases the item. Run state lives in the service worker, so it survives page loads. */
(function () {
  const R = globalThis.MocRecipe;
  const bg = (msg) => chrome.runtime.sendMessage(msg);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const rand = (a, b) => a + Math.random() * (b - a);
  const path = () => location.pathname;
  const env = {
    doc: document, path,
    pause: (s) => sleep((s != null ? s : rand(0.6, 1.8)) * 1000),
    tick: () => sleep(rand(8, 25)),
    async loadPhotos(d) {
      const out = [];
      for (const [i, u] of d.photo_urls.entries()) {
        const r = await bg({ t: "photo", path: u });
        if (r.status !== 200) throw new R.Guard(`photo ${i + 1} not available (${r.status})`);
        out.push({ name: `${String(i + 1).padStart(2, "0")}.jpg`, type: "image/jpeg", bytes: Uint8Array.from(atob(r.b64), (c) => c.charCodeAt(0)) });
      }
      return out;
    },
  };

  const VERSION = chrome.runtime.getManifest().version;

  function banner(text, kind, onStop) {
    let b = document.getElementById("moc-banner");
    if (!b) {
      b = document.createElement("div");
      b.id = "moc-banner";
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
    await bg({ t: "stop" });
    banner(text, kind || "done");
    if (kind === "error") await bg({ t: "badge", text: "!" });
  }

  async function release(run) {
    if (run.item) await bg({ t: "api", method: "POST", path: `/api/publish/queue/${run.item.id}/release` });
  }

  async function stopByUser() {
    const run = await bg({ t: "state" });
    if (run) await release(run);
    await finish("stopped by you, item released", "error");
  }

  async function step(run) {
    banner(`${run.dry ? "DRY RUN" : "publishing"}: ${run.step}${run.item ? " - " + run.item.payload.title : ""}`, "info", stopByUser);
    await bg({ t: "badge", text: run.dry ? "dry" : "on" });
    env.allowDialog = run.step === "uploading" ? ["item listed"] : null;   // Vinted's success dialog after Upload
    R.checkPage(env);

    if (run.step === "claim") {
      if (run.resumeAt && Date.now() < run.resumeAt) { await sleep(run.resumeAt - Date.now()); }
      const s = await bg({ t: "settings" });
      if (!run.dry && R.capReached(s.day.n, s.maxPerDay)) return finish(`daily limit ${s.maxPerDay} reached (raise it in the extension popup)`, "done");
      const r = await bg({ t: "api", method: "POST", path: "/api/publish/queue/next" });
      if (r.status === 409) throw new R.Guard("queue already has an item publishing: release it in Settings > Data");
      if (r.status !== 200) throw new R.Guard(`app answered ${r.status} on claim (is it running on :8100?)`);
      if (!r.body) return finish(`queue empty, ${run.published} published`, "done");
      const item = r.body;
      await bg({ t: "save", patch: { item, step: "fill" } });
      const target = new URL(item.open_url);
      if (target.pathname !== location.pathname) { location.href = item.open_url; return; }
      return step({ ...run, item, step: "fill" });
    }

    if (run.step === "fill") {
      try {
        for (let w = 0; !document.querySelector(`[data-testid='${R.TID.title}']`); w++) {   // SPA renders after load
          R.checkPage(env);
          if (w >= 15) throw new R.Guard("form did not appear (wrong page?)");
          await sleep(1000);
        }
        await R.fillForm(env, run.item);
      } catch (e) { e.item = run.item; throw e; }
      if (run.dry) {
        await release(run);
        return finish(`DRY RUN OK: "${run.item.payload.title}" filled and read back, nothing uploaded, item released`, "done");
      }
      await bg({ t: "save", patch: { step: "uploading" } });
      env.doc.querySelector(`[data-testid='${R.TID.save}']`).click();
      return step({ ...run, step: "uploading" });
    }

    if (run.step === "uploading") {                       // Upload was clicked: from here an error marks the item failed
      for (let waited = 0; !path().includes("/member/"); waited++) {
        R.checkPage(env);
        if (waited >= 30) {
          const errs = R.formErrors(document);
          throw new R.Guard("no redirect after Upload" + (errs.length ? ", Vinted says: " + errs.join(" | ") : " (no form error found; check the form in the tab)"));
        }
        await sleep(1000);
      }
      await env.pause(2.0);
      R.checkPage(env);
      if (run.item.mode === "update") return report(run, run.item.url);
      const q = await bg({ t: "api", method: "GET", path: "/api/publish/queue?state=published&state=failed" });
      if (q.status !== 200) throw new R.Guard(`app answered ${q.status} on the queue read; check Vinted for the new item`);
      const known = R.idsOf((q.body || []).map((e) => e.url));
      const scrollNudge = () => {
        document.querySelector("[class*='feed-grid']")?.scrollIntoView({ block: "center" });
        window.scrollTo(0, document.body.scrollHeight);   // lazy grid; never touches the "Item listed" dialog
      };
      const poll = async (secs) => {
        for (let w = 0; w < secs; w++) {
          const h = R.findItemLink(document, known);
          if (h) return h;
          R.checkPage(env);
          if (w % 3 === 2) scrollNudge();
          await sleep(1000);
        }
        return R.findItemLink(document, known);
      };
      let href = null, waited = 0;
      if (!run.reloaded) {
        href = await poll(30);
        waited = 30;
        if (!href) {                                      // once: reload the profile (flag saved first, so no loop)
          await bg({ t: "save", patch: { reloaded: true } });
          location.reload();
          return;
        }
      } else {
        waited = 30;
        href = await poll(20);
        waited += 20;
      }
      if (!href) throw new R.Guard(`uploaded item not found on the profile page (${R.describeProfile(document, known)} waited=${waited}s ext=${VERSION})`);
      await bg({ t: "save", patch: { step: "readurl", reloaded: false } });
      location.href = href;
      return;
    }

    if (run.step === "readurl") {
      if (!location.pathname.includes("/items/")) throw new R.Guard("uploaded item not found on the profile page");
      let shown = "";
      for (let w = 0; !(shown = (document.querySelector("h1")?.textContent || "").trim()); w++) {   // SPA renders after load
        R.checkPage(env);
        if (w >= 15) throw new R.Guard("item page did not show a title");
        await sleep(1000);
      }
      R.checkItemTitle(shown, run.item.payload.title);
      return report(run, R.itemUrl(document, location.href));
    }
  }

  async function report(run, url) {
    const r = await bg({ t: "api", method: "POST", path: `/api/publish/queue/${run.item.id}/result`, json: { state: "published", url } });
    if (r.status !== 200) throw new R.Guard(`app refused the result (${r.status}); check Vinted for ${url}`);
    await bg({ t: "bump" });
    const published = run.published + 1;
    const gap = (90 + rand(0, 45)) * 1000;
    await bg({ t: "save", patch: { item: null, step: "claim", published, resumeAt: Date.now() + gap } });
    banner(`published ${published}: ${url}. Next item in ${Math.round(gap / 1000)} s`, "info", stopByUser);
    await sleep(gap);
    const next = await bg({ t: "state" });
    if (next) return step(next);
  }

  async function guardStop(run, e) {
    const uploadClicked = ["uploading", "readurl"].includes(run.step);
    if (uploadClicked) e = new R.Guard("after Upload: " + e.message);
    if (run.item) {
      if (uploadClicked) await bg({ t: "api", method: "POST", path: `/api/publish/queue/${run.item.id}/result`, json: { state: "failed", error: String(e.message).slice(0, 500) } });
      else await release(run);
    }
    await finish(`${e.message}${uploadClicked ? " (marked failed: check Vinted)" : run.item ? " (item released)" : ""}`, "error");
  }

  async function main() {
    let run = await bg({ t: "state" });
    if (!run && location.hash === "#moc-publish") {
      const s = await bg({ t: "settings" });
      history.replaceState(null, "", location.pathname + location.search);
      run = { active: true, dry: s.dry, step: "claim", published: 0, item: null };
      const started = await bg({ t: "start", run });
      if (started && started.busy) {
        banner("A publish run is already working in another tab; this item stays queued and is taken next.", "info");
        await sleep(4000);
        await bg({ t: "closeTab" });
        return;                                                    // touch nothing else: no claim, no queue call
      }
      run = await bg({ t: "state" });
    }
    if (!run) return;
    try { await step(run); }
    catch (e) {
      if (e instanceof R.Guard || e.name === "Guard") return guardStop((await bg({ t: "state" })) || run, e);
      return guardStop((await bg({ t: "state" })) || run, new Error("unexpected error: " + e.message));
    }
  }

  main();
})();
