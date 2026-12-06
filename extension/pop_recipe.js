/* Population report recipe (PSA): pure helpers for the content script, tested in test/pop_recipe.test.js.
 * Reads the rendered tables of psacard.com/pop in the user's own tab and nothing else: never reads cookies / storage, never types
 * into a login or captcha, never clicks anything but the page-length select / table filter of the report itself. */
(function (root) {
  const BLOCK_PATH = /\/(log-?in|sign-?in|signup)(\/|$)/i;
  const BLOCK_HOST = /collectors\.com$/i;
  const BLOCK_TITLE = /^(just a moment|attention required|access denied|are you a robot)/i;
  const BLOCK_TEXT = ["verify you are human", "unusual activity", "sign in or create an account", "captcha"];
  const TABLE = { category: "main table", year: "#tableSets", set: "#tablePSA" };
  const ROWS = { category: "main table tbody tr a[href]", year: "#tableSets tbody tr a[href]", set: "#tablePSA tbody tr strong" };

  class Guard extends Error { constructor(m) { super(m); this.name = "Guard"; } }

  /** Why this page must stop the run, or null. `loc` = {hostname, pathname}. */
  function blockReason(loc, title, bodyText) {
    if (BLOCK_HOST.test(loc.hostname || "") || BLOCK_PATH.test(loc.pathname || "")) return "PSA asks for a login: log in to PSA in this Chrome, then run again";
    if (BLOCK_TITLE.test((title || "").trim())) return `challenge page ("${(title || "").trim().slice(0, 40)}"): solve it yourself, then run again`;
    const low = String(bodyText || "").toLowerCase();
    const w = BLOCK_TEXT.find((t) => low.includes(t));
    return w ? `blocking page text: '${w}'` : null;
  }

  const strip = (u) => String(u || "").split("#")[0].replace(/\/+$/, "");
  const sameTarget = (itemUrl, here) => strip(itemUrl) === strip(here);

  const hasRows = (doc, kind) => doc.querySelectorAll(ROWS[kind]).length > 0;

  function bigSelect(doc, name) {
    const sel = doc.querySelector(`select[name='${name}']`) || doc.querySelector("select[name$='_length']");
    if (!sel) return null;
    const best = [...sel.options].map((o) => Number(o.value)).filter((n) => n > 0).sort((a, b) => b - a)[0];
    return best ? { sel, best } : null;
  }

  /** Show every row: the report's own page-length select to its largest value (set page default shows 300 of 372). */
  function expandRows(doc, kind, fire) {
    const found = bigSelect(doc, kind === "year" ? "tableSets_length" : "tablePSA_length");
    if (!found) return false;
    found.sel.value = String(found.best);
    fire(found.sel, "change");
    return true;
  }

  /** Year page: narrow the 1,200+ sets to the Pokemon ones with the report's own filter box (placeholder "Search"). */
  function filterPokemon(doc, fire) {
    const box = [...doc.querySelectorAll("input")].find((i) => i.placeholder === "Search");
    if (!box) return false;
    box.value = "Pokemon";
    fire(box, "input");
    fire(box, "keyup");
    return true;
  }

  /** Does the table show everything it has? DataTables info line: "Showing 1 to 372 of 372" / "... of 211 (filtered from 1,259 ...)". */
  function allShown(doc, kind) {
    const info = doc.querySelector(kind === "year" ? "#tableSets_info" : "#tablePSA_info");
    if (!info) return true;
    const m = /Showing\s+(\d[\d,]*)\s+to\s+(\d[\d,]*)\s+of\s+(\d[\d,]*)/i.exec(info.textContent || "");
    if (!m) return true;
    const n = (s) => Number(s.replace(/,/g, ""));
    return n(m[2]) >= n(m[3]);
  }

  /** HTML to post: the table(s) only, never the whole page (no scripts, no account menu). */
  function payload(doc, kind) {
    const els = [...doc.querySelectorAll(TABLE[kind])];
    return els.map((e) => e.outerHTML).join("\n");
  }

  const api = { Guard, blockReason, sameTarget, hasRows, expandRows, filterPokemon, allShown, payload, ROWS };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.MocPop = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
