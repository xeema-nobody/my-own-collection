// @vitest-environment jsdom
import { createRequire } from "node:module";
import { describe, expect, it } from "vitest";

const P = createRequire(import.meta.url)("../pop_recipe.js");
const fire = (el, type) => el.dispatchEvent(type === "keyup" ? new KeyboardEvent("keyup", { bubbles: true }) : new Event(type, { bubbles: true }));

describe("blockReason", () => {
  it("login host / path, challenge title and blocking text stop the run", () => {
    expect(P.blockReason({ hostname: "app.collectors.com", pathname: "/signin" }, "x", "")).toMatch(/log in to PSA/);
    expect(P.blockReason({ hostname: "www.psacard.com", pathname: "/login" }, "x", "")).toMatch(/log in to PSA/);
    expect(P.blockReason({ hostname: "www.psacard.com", pathname: "/pop" }, "Just a moment...", "")).toMatch(/challenge/);
    expect(P.blockReason({ hostname: "www.psacard.com", pathname: "/pop" }, "t", "Please verify you are human")).toMatch(/blocking/);
  });
  it("a normal pop page is fine", () => {
    expect(P.blockReason({ hostname: "www.psacard.com", pathname: "/pop/tcg-cards/2023/227655" }, "2023 TCG Cards | PSA Population", "Pokemon Mew EN-151")).toBeNull();
  });
});

describe("targets", () => {
  it("sameTarget ignores the hash and a trailing slash", () => {
    expect(P.sameTarget("https://www.psacard.com/pop/tcg-cards/156940#moc-pop", "https://www.psacard.com/pop/tcg-cards/156940/")).toBe(true);
    expect(P.sameTarget("https://www.psacard.com/pop/tcg-cards/2023/227655", "https://www.psacard.com/pop/tcg-cards/156940")).toBe(false);
  });
});

const SET = `<table id="tablePSA"><thead><tr><th>Card No.</th></tr></thead><tbody><tr><td>001</td><td><strong>Bulbasaur</strong></td></tr></tbody></table>
  <div id="tablePSA_info">Showing 1 to 300 of 372</div>
  <select name="tablePSA_length"><option value="300">300</option><option value="400">400</option><option value="500">500</option></select>`;

describe("tables", () => {
  it("hasRows per kind, payload = the table only (no scripts, no menu)", () => {
    document.body.innerHTML = `<nav>account menu</nav><script>1</script>${SET}`;
    expect(P.hasRows(document, "set")).toBe(true);
    expect(P.hasRows(document, "year")).toBe(false);
    const html = P.payload(document, "set");
    expect(html.startsWith("<table id=\"tablePSA\"")).toBe(true);
    expect(html).not.toContain("account menu");
  });
  it("expandRows picks the largest page length and fires change", () => {
    document.body.innerHTML = SET;
    const sel = document.querySelector("select");
    let changed = 0;
    sel.addEventListener("change", () => changed++);
    expect(P.expandRows(document, "set", fire)).toBe(true);
    expect(sel.value).toBe("500");
    expect(changed).toBe(1);
  });
  it("allShown reads the DataTables info line, also with a filtered suffix and thousands separators", () => {
    document.body.innerHTML = SET;
    expect(P.allShown(document, "set")).toBe(false);
    document.querySelector("#tablePSA_info").textContent = "Showing 1 to 372 of 372";
    expect(P.allShown(document, "set")).toBe(true);
    document.body.innerHTML = `<div id="tableSets_info">Showing 1 to 50 of 211 (filtered from 1,259 total entries)</div>`;
    expect(P.allShown(document, "year")).toBe(false);
    document.querySelector("#tableSets_info").textContent = "Showing 1 to 211 of 211 (filtered from 1,259 total entries)";
    expect(P.allShown(document, "year")).toBe(true);
  });
  it("filterPokemon types into the table filter box only", () => {
    document.body.innerHTML = `<input placeholder="Search PSA Pop Report"><input placeholder="Search">`;
    const [a, b] = document.querySelectorAll("input");
    expect(P.filterPokemon(document, fire)).toBe(true);
    expect(a.value).toBe("");
    expect(b.value).toBe("Pokemon");
    document.body.innerHTML = "";
    expect(P.filterPokemon(document, fire)).toBe(false);
  });
});
