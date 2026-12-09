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
  const REPUBLISH_TEXT = { delete: "deleting the old item", waitgone: "waiting for Vinted to drop it", verifygone: "checking the old item is gone", gone: "verified gone, publishing anew" };
  const NEW_URL = `${location.origin}/items/new`;
  const oldId = (run) => R.itemPathId(new URL(run.item.url).pathname);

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
    const republishing = ["delete", "waitgone", "verifygone", "gone"].includes(run.step);
    banner(`${run.dry ? "DRY RUN" : republishing ? "REPUBLISH" : "publishing"}: ${REPUBLISH_TEXT[run.step] || run.step}${run.item ? " - " + run.item.payload.title : ""}`, "info", stopByUser);
    await bg({ t: "badge", text: run.dry ? "dry" : "on" });
    env.allowDialog = run.step === "uploading" ? ["item listed"] : null;   // Vinted's success dialog after Upload
    env.allowNotFound = ["delete", "verifygone", "gone"].includes(run.step);   // the old item may be gone: 404 is the expected answer (also on the page "gone" runs on: verifygone hands over without a reload)
    if (run.step !== "waitgone") R.checkPage(env);                          // waitgone only sleeps; Vinted's redirect page is not read

    if (run.step === "claim") {
      if (run.resumeAt && Date.now() < run.resumeAt) { await sleep(run.resumeAt - Date.now()); }
      const s = await bg({ t: "settings" });
      const r = await bg({ t: "api", method: "POST", path: "/api/publish/queue/next" });
      if (r.status === 409) throw new R.Guard("queue already has an item publishing: release it in Settings > Data");
      if (r.status !== 200) throw new R.Guard(`app answered ${r.status} on claim (is it running on :8100?)`);
      if (!r.body) {
        await finish(`queue empty, ${run.published} published`, "done");
        if (run.lastMode === "update" && !run.dry) { await sleep(3000); await bg({ t: "closeTab" }); }   // a pure update run leaves no tab behind
        return;
      }
      const item = r.body;
      if (!run.dry && R.countsInCap(item.mode) && R.capReached(s.day.n, s.maxPerDay)) {   // updates are not uploads: they never hit the cap
        await release({ item });
        return finish(`daily limit ${s.maxPerDay} reached (raise it in the extension popup)`, "done");
      }
      if (item.mode === "republish") {                    // delete the old item first; the create steps follow after /deleted
        await bg({ t: "save", patch: { item, step: "delete", gonetries: 0, deleteClicked: false, dryNote: null } });
        if (new URL(item.open_url).pathname !== location.pathname) { location.href = item.open_url; return; }
        return step({ ...run, item, step: "delete", gonetries: 0, deleteClicked: false });
      }
      await bg({ t: "save", patch: { item, step: "fill" } });
      const target = new URL(item.open_url);
      if (target.pathname !== location.pathname) { location.href = item.open_url; return; }
      return step({ ...run, item, step: "fill" });
    }

    if (run.step === "delete") return deleteStep(run);

    if (run.step === "waitgone") {                         // sleep out Vinted's drop time, then open the old url again
      if (run.goneAt && Date.now() < run.goneAt) await sleep(run.goneAt - Date.now());
      await bg({ t: "save", patch: { step: "verifygone" } });
      location.href = run.item.url;
      return;
    }

    if (run.step === "verifygone") {
      await settle(run);
      if (!R.isItemGone(document, path(), oldId(run))) {
        const n = run.gonetries || 0;
        if (n >= R.GONE_MAX_RECHECKS) throw new R.Guard("item still online ~60 s after Delete");
        await bg({ t: "save", patch: { gonetries: n + 1 } });
        banner(`REPUBLISH: old item still online, re-check ${n + 1}/${R.GONE_MAX_RECHECKS} in ${R.GONE_RECHECK_S} s - ${run.item.payload.title}`, "info", stopByUser);
        await sleep(R.GONE_RECHECK_S * 1000);
        location.reload();
        return;
      }
      return step({ ...run, step: "gone" });
    }

    if (run.step === "gone") {                             // verified gone: the app drops its link, the entry becomes a plain create
      const r = await bg({ t: "api", method: "POST", path: `/api/publish/queue/${run.item.id}/deleted` });
      if (r.status !== 200) throw new R.Guard(`app refused /deleted (${r.status}); the old item is gone on Vinted, nothing was published`);
      const item = { ...run.item, ...r.body, mode: "create", url: null, open_url: NEW_URL };
      await bg({ t: "save", patch: { item, step: "fill" } });
      location.href = NEW_URL;
      return;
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
        return finish(run.dryNote ? `DRY RUN OK: ${run.dryNote}; form filled and read back, nothing deleted or uploaded, item released`
          : `DRY RUN OK: "${run.item.payload.title}" filled and read back, nothing uploaded, item released`, "done");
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

  /** Wait (max 15 s) until the old item page shows a verdict: item h1, 404 text or a redirect away. */
  async function settle(run) {
    for (let w = 0; w < 15 && !R.itemSettled(document, path(), oldId(run)); w++) { R.checkPage(env); await sleep(1000); }
  }

  /** Republish step 1: on the stored item page click Delete, confirm the modal, remember the drop time. Dry run: only look. */
  async function deleteStep(run) {
    await settle(run);
    const gone = R.isItemGone(document, path(), oldId(run));
    if (gone && !run.dry) return step({ ...run, step: "gone" });               // already deleted (by hand or by an earlier run)
    const title = run.item.payload.title, old = run.item.url;
    if (!gone) {
      const del = R.checkOwnerItemPage(document, path(), oldId(run));         // right item, owner buttons, Delete found
      if (run.dry) {                                                           // never click: continue as a create dry run
        const dryNote = `would delete "${title}" (${old}) then publish it anew`;
        const item = { ...run.item, mode: "create", url: null, open_url: NEW_URL };
        await bg({ t: "save", patch: { item, step: "fill", dryNote } });
        banner(`DRY RUN: found the Delete button, ${dryNote}`, "info", stopByUser);
        await sleep(1500);
        location.href = NEW_URL;
        return;
      }
      // The item page is server-rendered: the Delete button is visible before the page's scripts are attached, and an early click
      // does nothing (live 2026-12-09: no modal after the click, a manual click later worked). So wait a moment first, and click
      // again (it only opens the modal, never deletes) until the confirmation modal shows.
      await sleep(2000);
      await bg({ t: "save", patch: { deleteClicked: true } });
      let ok = null;
      for (let attempt = 0; attempt < 4 && !ok; attempt++) {
        R.findDeleteButton(document).click();                     // looked up again: hydration may have replaced the node
        for (let w = 0; w < 8 && !ok; w++) {                                   // the modal opens a moment after the click
          try { ok = R.confirmDeleteDialog(document); }
          catch (e) { if (!/did not open/.test(e.message)) throw e; await sleep(500); }
        }
      }
      if (!ok) throw new R.Guard(`delete confirmation dialog did not open after 4 clicks on ${R.describeEl(R.findDeleteButton(document))} (${[...document.querySelectorAll("[role=dialog]")].length} dialogs)`);
      ok.click();                                                              // only this modal's Delete; any other dialog throws
      const secs = Math.round(rand(R.GONE_WAIT_S[0], R.GONE_WAIT_S[1]));
      await bg({ t: "save", patch: { step: "waitgone", goneAt: Date.now() + secs * 1000 } });
      banner(`REPUBLISH: waiting ${secs} s for Vinted to drop it - ${title}`, "info", stopByUser);
      await sleep(secs * 1000);
      return step({ ...run, step: "waitgone", deleteClicked: true, goneAt: 0 });
    }
    // dry run and the old item is already gone: nothing to delete, show the create dry run
    const dryNote = `old item already gone ("${title}", ${old}); would publish it anew`;
    await bg({ t: "save", patch: { item: { ...run.item, mode: "create", url: null, open_url: NEW_URL }, step: "fill", dryNote } });
    location.href = NEW_URL;
  }

  async function report(run, url) {
    const r = await bg({ t: "api", method: "POST", path: `/api/publish/queue/${run.item.id}/result`, json: { state: "published", url } });
    if (r.status !== 200) throw new R.Guard(`app refused the result (${r.status}); check Vinted for ${url}`);
    const mode = run.item.mode;
    if (R.countsInCap(mode)) await bg({ t: "bump" });
    const published = run.published + 1;
    const gap = R.gapMs(mode);
    await bg({ t: "save", patch: { item: null, step: "claim", published, lastMode: mode, resumeAt: Date.now() + gap } });
    banner(`${mode === "update" ? "updated" : "published"} ${published}: ${url}. Next item in ${Math.round(gap / 1000)} s`, "info", stopByUser);
    await sleep(gap);
    const next = await bg({ t: "state" });
    if (next) return step(next);
  }

  async function guardStop(run, e) {
    const uploadClicked = ["uploading", "readurl"].includes(run.step);
    if (uploadClicked) e = new R.Guard("after Upload: " + e.message);
    else if (run.deleteClicked && ["delete", "waitgone", "verifygone", "gone"].includes(run.step))
      e = new R.Guard(e.message + " - Delete was clicked: the old item may already be gone, the next run detects it");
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
