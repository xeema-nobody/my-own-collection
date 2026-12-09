// @vitest-environment jsdom
import { createRequire } from "node:module";
import { beforeEach, describe, expect, it } from "vitest";

const R = createRequire(import.meta.url)("../recipe.js");

const FORM = (extra = "") => `
  <input type="file" data-testid="add-photos-input">
  <input data-testid="title--input"><textarea data-testid="description--input"></textarea>
  <input data-testid="catalog-select-dropdown-input" value="Single trading cards">
  <input data-testid="brand-select-dropdown-input" value="Pokémon">
  <button data-testid="category-condition-single-list-input">Select</button>
  <ul id="opts" hidden><li><span>Very good</span></li><li><span>New</span></li></ul>
  <div data-testid="1-package-size--cell">small</div>
  <input data-testid="price-input--input">
  <button data-testid="upload-form-save-button">Upload</button>${extra}`;

let path;
const env = (over = {}) => ({ doc: document, path: () => path, pause: async () => {}, tick: async () => {}, loadPhotos: async () => [], ...over });
const item = (over = {}, p = {}) => ({ mode: "create", files: ["01.jpg"], payload: { title: "Charizard - Base 4", description: "Line 1\nLine 2", price: 1500,
  condition: "Very good", parcel: "small", ...p }, ...over });

// jsdom has no DataTransfer / assignable input.files: minimal stand-ins
class DT { constructor() { this.list = []; this.items = { add: (f) => this.list.push(f) }; } get files() { return this.list; } }

beforeEach(() => {
  path = "/items/new";
  window.DataTransfer = DT;
  document.body.innerHTML = FORM();
  Object.defineProperty(document.querySelector("[data-testid='add-photos-input']"), "files", { value: null, writable: true });
  // choosing the condition shows the picked value in the trigger button, as Vinted does
  document.querySelector("#opts").querySelectorAll("span").forEach((s) => s.addEventListener("click", () => {
    document.querySelector("[data-testid='category-condition-single-list-input']").textContent = s.textContent;
  }));
});

describe("money", () => {
  it("cents <-> euros", () => {
    expect(R.centsToEuros(1500)).toBe("15.00");
    expect(R.centsToEuros(5)).toBe("0.05");
    expect(R.centsToEuros(1999)).toBe("19.99");
  });
  it("parses shown prices", () => {
    for (const [s, c] of [["15.00", 1500], ["15,00", 1500], ["€ 1.234,50", 123450], ["1,234.50", 123450], ["0,05", 5]]) expect(R.parseCents(s)).toBe(c);
    expect(R.parseCents("")).toBeNull();
    expect(R.parseCents("abc")).toBeNull();
  });
});

describe("guards", () => {
  it.each(["/member/login", "/session", "/member/signup"])("login url %s", (p) => {
    path = p;
    expect(() => R.checkPage(env())).toThrow(/login or session/);
  });
  it("captcha text", () => {
    document.body.textContent = "Please complete the CAPTCHA";
    expect(() => R.checkPage(env())).toThrow(/captcha/i);
  });
  it("404 page", () => {
    document.body.textContent = "Pagina niet gevonden";
    expect(() => R.checkPage(env())).toThrow(/404/);
  });
  it("rating modal: one click on the backdrop closes it and never fails the run; other dialogs still do", () => {
    document.body.innerHTML = `<div id="backdrop"><div role="dialog" data-testid="feedback-modal">Please rate What do you think of our upload process?</div></div>`;
    let clicks = 0;
    document.getElementById("backdrop").addEventListener("click", (e) => { if (e.target.id === "backdrop") { clicks++; e.currentTarget.remove(); } });
    expect(() => R.checkPage(env())).not.toThrow();
    expect(clicks).toBe(1);
    expect(document.querySelector("[data-testid=feedback-modal]")).toBeNull();
    expect(() => R.checkPage(env())).not.toThrow();
    expect(clicks).toBe(1);
    document.body.innerHTML = `<div role="dialog">Item must be unused</div>`;
    expect(() => R.checkPage(env())).toThrow(/unexpected dialog/);
  });
  it("rating modal that stays open is clicked only once, not an error", () => {
    document.body.innerHTML = `<div role="dialog" data-testid="feedback-modal">Please rate</div>`;
    let clicks = 0;
    document.body.addEventListener("click", () => clicks++);
    R.checkPage(env()); R.checkPage(env());
    expect(clicks).toBe(1);
  });
  it("expected success dialog is allowed only when named", () => {
    document.body.insertAdjacentHTML("beforeend", `<div role="dialog">Pokémon Very good €1.50 Item listed Fact: uploading more items speeds up sales.</div>`);
    expect(() => R.checkPage(env())).toThrow(/unexpected dialog/);
    expect(() => R.checkPage({ ...env(), allowDialog: ["item listed"] })).not.toThrow();
    document.body.insertAdjacentHTML("beforeend", `<div role="dialog">Item must be unused</div>`);
    expect(() => R.checkPage({ ...env(), allowDialog: ["item listed"] })).toThrow(/Item must be unused/);
  });

  it("open dialog, but not a hidden one", () => {
    document.body.insertAdjacentHTML("beforeend", `<div role="dialog" aria-hidden="true"></div>`);
    expect(() => R.checkPage(env())).not.toThrow();
    document.body.insertAdjacentHTML("beforeend", `<div role="dialog" style="display:none">cookies</div><div style="visibility:hidden"><div role="dialog">x</div></div>`);
    expect(() => R.checkPage(env())).not.toThrow();
    document.body.insertAdjacentHTML("beforeend", `<div role="dialog" data-testid="unused-dlg">Item must be unused</div>`);
    expect(() => R.checkPage(env())).toThrow(/unexpected dialog open: <div testid=unused-dlg> "Item must be unused"/);
  });
  it("clean page passes", () => expect(() => R.checkPage(env())).not.toThrow());
});

describe("fillForm", () => {
  it("create: types fields, picks condition + parcel, reads back", async () => {
    document.querySelector("#opts").hidden = false;
    const clicked = [];
    document.querySelector("[data-testid='1-package-size--cell']").addEventListener("click", () => clicked.push("small"));
    let photos = 0;
    await R.fillForm(env({ loadPhotos: async () => { photos++; return []; }, doc: document }), item()).catch((e) => { throw e; });
    expect(document.querySelector("[data-testid='title--input']").value).toBe("Charizard - Base 4");
    expect(document.querySelector("[data-testid='description--input']").value).toBe("Line 1\nLine 2");
    expect(document.querySelector("[data-testid='price-input--input']").value).toBe("15.00");
    expect(clicked).toEqual(["small"]);
    expect(photos).toBe(1);
  });

  it("typing fires input events React listens to", async () => {
    const seen = [];
    document.querySelector("[data-testid='title--input']").addEventListener("input", (e) => seen.push(e.target.value));
    await R.typeInto(env(), "title--input", "abcdefghij");
    expect(seen.at(-1)).toBe("abcdefghij");
    expect(seen.length).toBeGreaterThan(2);
  });

  it("update mode: title/description/price only", async () => {
    document.querySelector("[data-testid='catalog-select-dropdown-input']").value = "";
    let photos = 0;
    await R.fillForm(env({ loadPhotos: async () => { photos++; return []; } }), item({ mode: "update", files: ["01.jpg"] }));
    expect(photos).toBe(0);
    expect(document.querySelector("[data-testid='price-input--input']").value).toBe("15.00");
    expect(document.querySelector("[data-testid='category-condition-single-list-input']").textContent).toBe("Select");
  });

  it("create guard: category not auto-filled", async () => {
    document.querySelector("[data-testid='catalog-select-dropdown-input']").value = "";
    await expect(R.fillForm(env(), item())).rejects.toThrow(/category not auto-filled/);
  });

  it("create guard: condition option missing", async () => {
    await expect(R.fillForm(env(), item({}, { condition: "Brand new" }))).rejects.toThrow(/condition option/);
  });

  it("guard: dialog appears after picking the condition (slab)", async () => {
    document.querySelector("#opts").hidden = false;
    document.querySelector("#opts span").addEventListener("click", () => document.body.insertAdjacentHTML("beforeend", `<div role="dialog">Item must be unused</div>`));
    await expect(R.fillForm(env(), item())).rejects.toThrow(/dialog/);
  });

  it("guard: login page mid-run", async () => {
    await expect(R.fillForm(env({ path: () => "/member/login" }), item())).rejects.toThrow(/login/);
  });

  it("read-back mismatch is a Guard (price reformatted by the page)", async () => {
    const price = document.querySelector("[data-testid='price-input--input']");
    price.addEventListener("input", () => { Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(price, "99.00"); });
    await expect(R.fillForm(env({ doc: document }), item({ mode: "update" }))).rejects.toBeInstanceOf(R.Mismatch);
  });

  it("missing field is a Guard, not a crash", async () => {
    document.querySelector("[data-testid='title--input']").remove();
    await expect(R.fillForm(env(), item({ mode: "update" }))).rejects.toThrow(/field missing/);
  });
});

describe("photos", () => {
  it("sets files on the input via DataTransfer and fires change", () => {
    const input = document.querySelector("[data-testid='add-photos-input']");
    let changed = 0;
    input.addEventListener("change", () => changed++);
    R.setPhotos(env(), [{ name: "01.jpg", bytes: new Uint8Array([1, 2]) }, { name: "02.jpg", bytes: new Uint8Array([3]) }]);
    expect(input.files.map((f) => f.name)).toEqual(["01.jpg", "02.jpg"]);
    expect(input.files[0].type).toBe("image/jpeg");
    expect(changed).toBe(1);
  });
});

// real markup of Vinted's member profile (2026-12-04): empty overlay links, bare id href, no title / aria / text
const card = (id, base = "https://www.vinted.nl") => `<div class="feed-grid__item"><a data-testid="product-item-id-${id}--overlay-link" href="${base}/items/${id}" class="new-item-box__overlay"></a><div>12 views</div></div>`;

describe("profile page", () => {
  it("picks the highest id (the newest listing) among empty overlay links", () => {
    document.body.innerHTML = [card("9242890736"), card("11087385581"), card("10500000000")].join("");
    expect(R.findItemLink(document, [])).toBe("https://www.vinted.nl/items/11087385581");
  });
  it("compares ids numerically: more digits is bigger, no precision loss", () => {
    document.body.innerHTML = [card("999999999"), card("1000000000"), card("12345678901234567891"), card("12345678901234567890")].join("");
    expect(R.findItemLink(document, [])).toBe("https://www.vinted.nl/items/12345678901234567891");
  });
  it("ignores ids the queue already knows (published / failed urls)", () => {
    document.body.innerHTML = [card("11087385581"), card("9242890736"), card("9000000001")].join("");
    expect(R.findItemLink(document, ["11087385581"])).toBe("https://www.vinted.nl/items/9242890736");
    expect(R.findItemLink(document, ["11087385581", "9242890736", "9000000001"])).toBeNull();
  });
  it("empty grid or no item links -> null", () => {
    document.body.innerHTML = `<div class="feed-grid"></div><a href="/member/1-me">me</a>`;
    expect(R.findItemLink(document, [])).toBeNull();
    document.body.innerHTML = "";
    expect(R.findItemLink(document, undefined)).toBeNull();
  });
  it("falls back to any /items/ link when the overlay testid is gone", () => {
    document.body.innerHTML = `<a href="https://www.vinted.nl/items/5-a">a</a><a href="https://www.vinted.nl/items/77-b">b</a><a href="/items/new">new</a>`;
    expect(R.findItemLink(document, [])).toBe("https://www.vinted.nl/items/77-b");
  });
  it("collects ids from urls", () => {
    expect(R.idsOf(["https://www.vinted.nl/items/11087385581-imposter-oak", null, "https://www.vinted.nl/items/55", "junk", undefined])).toEqual(["11087385581", "55"]);
    expect(R.idsOf(undefined)).toEqual([]);
  });
});

describe("describeProfile", () => {
  const rel = (id) => card(id, "");
  it("summarises overlay cards with relative hrefs: counts, first 5 ids, known", () => {
    document.body.innerHTML = ["11087738719", "11087385581", "10500000000", "9242890736", "9000000001", "8000000001", "7000000001"].map(rel).join("");
    expect(R.describeProfile(document, ["11087385581", 5])).toBe("overlay=7 items=7 ids=[11087738719,11087385581,10500000000,9242890736,9000000001] known=2");
  });
  it("empty grid", () => {
    document.body.innerHTML = `<div class="feed-grid"></div>`;
    expect(R.describeProfile(document, [])).toBe("overlay=0 items=0 ids=[] known=0");
    expect(R.describeProfile(document, undefined)).toBe("overlay=0 items=0 ids=[] known=0");
  });
});

describe("uploaded item verification", () => {
  it("accepts the same title (trim, case-insensitive)", () => {
    expect(() => R.checkItemTitle("  Imposter Professor Oak - Celebrations: Classic Collection 73 ", "imposter professor oak - celebrations: classic collection 73")).not.toThrow();
  });
  it.each([["Pikachu - Base 58", "Charizard - Base 4"], ["", "Charizard"], [null, "Charizard"], ["Charizard - Base 4 - extra", "Charizard - Base 4"]])("refuses %j vs %j", (shown, want) => {
    expect(() => R.checkItemTitle(shown, want)).toThrow(/not the one uploaded/);
    expect(() => R.checkItemTitle(shown, want)).toThrow(R.Guard);
  });
  it("reports the canonical url, else the location without query / hash", () => {
    document.head.innerHTML = `<link rel="canonical" href="https://www.vinted.nl/items/11087385581-imposter-oak">`;
    expect(R.itemUrl(document, "https://www.vinted.nl/items/11087385581?x=1#y")).toBe("https://www.vinted.nl/items/11087385581-imposter-oak");
    document.head.innerHTML = "";
    expect(R.itemUrl(document, "https://www.vinted.nl/items/11087385581-imposter-oak?referrer=catalog#top")).toBe("https://www.vinted.nl/items/11087385581-imposter-oak");
  });
});

describe("form errors", () => {
  it("reads aria-invalid fields with their message and error texts", () => {
    document.body.innerHTML = `<input data-testid="title--input" aria-invalid="true" aria-describedby="m"><span id="m">Title has too many capital letters</span>
      <div data-testid="price-error">Price too low</div><div>fine</div>`;
    expect(R.formErrors(document)).toEqual(["Title has too many capital letters", "Price too low"]);
  });
  it("empty when the form has no error", () => {
    document.body.innerHTML = `<input data-testid="title--input"><p>Sell an item Photos Main</p>`;
    expect(R.formErrors(document)).toEqual([]);
  });
});

describe("daily cap", () => {
  it("parseCap: positive integer, anything else means no limit", () => {
    expect([R.parseCap("10"), R.parseCap(25), R.parseCap(500)]).toEqual([10, 25, 500]);
    expect([R.parseCap(""), R.parseCap(null), R.parseCap("0"), R.parseCap("-3"), R.parseCap("2.5"), R.parseCap("x")]).toEqual([null, null, null, null, null, null]);
  });
  it("capReached: null never stops", () => {
    expect(R.capReached(10, 10)).toBe(true);
    expect(R.capReached(9, 10)).toBe(false);
    expect(R.capReached(100000, null)).toBe(false);
  });
});

describe("isLiveRun", () => {
  const run = { tab: 5 };
  const tab = (url) => ({ id: 5, url });
  it("is live when another vinted.nl tab holds the run", () => expect(R.isLiveRun(run, tab("https://www.vinted.nl/items/new"), 9)).toBe(true));
  it("is stale when the tab is gone", () => expect(R.isLiveRun(run, null, 9)).toBe(false));
  it("is stale when the tab left vinted.nl", () => expect(R.isLiveRun(run, tab("https://example.com/"), 9)).toBe(false));
  it("is not blocking for the run's own tab or without a run", () => {
    expect(R.isLiveRun(run, tab("https://www.vinted.nl/"), 5)).toBe(false);
    expect(R.isLiveRun(null, tab("https://www.vinted.nl/"), 9)).toBe(false);
  });
  it("does not match look-alike hosts", () => expect(R.isLiveRun(run, tab("https://vinted.nl.evil.com/"), 9)).toBe(false));
});

// --- Step 21 republish: markup is built from the user's description (visible text), the real DOM was not captured ---
const ITEM_PAGE = (extra = "") => `<h1>Charizard</h1><a href="/items/77/edit">Edit listing</a><button>Bump</button><button>Delete</button>${extra}`;
const MODAL = (title = "Delete item?", body = "By deleting this item, you confirm you have not sold it on Vinted.") =>
  `<div role="dialog"><h2>${title}</h2><p>${body}</p><button>Cancel</button><button>Delete</button></div>`;

describe("republish: findDeleteButton / checkOwnerItemPage", () => {
  it("finds the exact-text Delete button", () => {
    document.body.innerHTML = ITEM_PAGE();
    expect(R.findDeleteButton(document).textContent).toBe("Delete");
    expect(R.checkOwnerItemPage(document, "/items/77-old", "77").textContent).toBe("Delete");
  });
  it("ignores Delete inside a dialog and throws when missing", () => {
    document.body.innerHTML = `<button>Bump</button>${MODAL()}`;
    expect(() => R.findDeleteButton(document)).toThrow(/Delete button not found/);
    document.body.innerHTML = `<button>Delete draft</button>`;
    expect(() => R.findDeleteButton(document)).toThrow(/Delete button not found/);
  });
  it("refuses another item id, a foreign page (no Edit listing) and a non-item path", () => {
    document.body.innerHTML = ITEM_PAGE();
    expect(() => R.checkOwnerItemPage(document, "/items/78-x", "77")).toThrow(/not the item page/);
    expect(() => R.checkOwnerItemPage(document, "/items/770-x", "77")).toThrow(/not the item page/);
    expect(() => R.checkOwnerItemPage(document, "/member/1", "77")).toThrow(/not the item page/);
    document.body.innerHTML = `<h1>x</h1><button>Delete</button><button>Buy now</button>`;
    expect(() => R.checkOwnerItemPage(document, "/items/77-x", "77")).toThrow(/Edit listing/);
  });
});

describe("republish: confirmDeleteDialog", () => {
  it("returns the dialog's Delete, never Cancel", () => {
    document.body.innerHTML = ITEM_PAGE(MODAL());
    const b = R.confirmDeleteDialog(document);
    expect(b.textContent).toBe("Delete");
    expect(b.closest("[role=dialog]")).not.toBeNull();
  });
  it("throws without a dialog, with another dialog, or without a Delete button", () => {
    document.body.innerHTML = ITEM_PAGE();
    expect(() => R.confirmDeleteDialog(document)).toThrow(/did not open/);
    document.body.innerHTML = MODAL("Log in", "Please sign in");
    expect(() => R.confirmDeleteDialog(document)).toThrow(/unexpected dialog/);
    document.body.innerHTML = MODAL("Delete item?", "By deleting you have not sold it").replace("<button>Delete</button>", "");
    expect(() => R.confirmDeleteDialog(document)).toThrow(/Delete button not found in/);
    document.body.innerHTML = `<div role="dialog"><h2>Delete item?</h2><button>Cancel</button><button>Delete</button></div>`;   // no "not sold"
    expect(() => R.confirmDeleteDialog(document)).toThrow(/unexpected dialog/);
  });
  it("finds the modal when Vinted gives it no dialog role, and never the page's own Delete", () => {
    document.body.innerHTML = ITEM_PAGE(`<div class="modal"><h2>Delete item?</h2><p>By deleting this item, you confirm you have not sold it on Vinted.</p><div><button>Cancel</button><button id="m">Delete</button></div></div>`);
    expect(R.confirmDeleteDialog(document).id).toBe("m");
    document.body.innerHTML = ITEM_PAGE();                              // no modal: only the page's Delete
    expect(() => R.confirmDeleteDialog(document)).toThrow(/did not open/);
  });
  it("uses Vinted's test ids for the modal and its Delete button", () => {
    document.body.innerHTML = ITEM_PAGE(`<div role="dialog" data-testid="item-delete-modal"><h2>Delete item?</h2><h3>By deleting this item, you confirm you have not sold it on Vinted.</h3><button data-testid="item-delete-cancelation-button"><span>Cancel</span></button><button data-testid="item-delete-confirmation-button"><span><span>Delete</span></span></button></div>`);
    expect(R.confirmDeleteDialog(document).getAttribute("data-testid")).toBe("item-delete-confirmation-button");
  });
  it("ignores a hidden dialog", () => {
    document.body.innerHTML = MODAL().replace("<div", '<div hidden');
    expect(() => R.confirmDeleteDialog(document)).toThrow(/did not open/);
  });
});

describe("republish: isItemGone", () => {
  it("false while the item page shows", () => {
    document.body.innerHTML = ITEM_PAGE();
    expect(R.isItemGone(document, "/items/77-old", "77")).toBe(false);
  });
  it("true for 404 text, redirect away and a page without the item h1", () => {
    document.body.innerHTML = "<h1>Pagina niet gevonden</h1>";
    expect(R.isItemGone(document, "/items/77-old", "77")).toBe(true);
    document.body.innerHTML = ITEM_PAGE();
    expect(R.isItemGone(document, "/member/1", "77")).toBe(true);
    document.body.innerHTML = "<div>loading</div>";
    expect(R.isItemGone(document, "/items/77-old", "77")).toBe(true);
  });
  it("wait constants match the spec", () => {
    expect(R.GONE_WAIT_S).toEqual([20, 30]);
    expect([R.GONE_RECHECK_S, R.GONE_MAX_RECHECKS]).toEqual([15, 2]);
  });
});

describe("republish: checkPage allowNotFound", () => {
  it("skips only the 404 check", () => {
    path = "/items/77-old";
    document.body.innerHTML = "<p>Page not found</p>";
    expect(() => R.checkPage(env())).toThrow(/404/);
    expect(() => R.checkPage(env({ allowNotFound: true }))).not.toThrow();
    document.body.innerHTML = "<p>Page not found</p><p>please verify you are human</p>";
    expect(() => R.checkPage(env({ allowNotFound: true }))).toThrow(/blocking/);
    document.body.innerHTML = '<p>Page not found</p><div role="dialog">x</div>';
    expect(() => R.checkPage(env({ allowNotFound: true }))).toThrow(/unexpected dialog/);
    path = "/member/login";
    document.body.innerHTML = "<p>Page not found</p>";
    expect(() => R.checkPage(env({ allowNotFound: true }))).toThrow(/login/);
  });
});

describe("republish: itemSettled", () => {
  it("waits for h1 / 404 text / redirect", () => {
    document.body.innerHTML = "<div>loading</div>";
    expect(R.itemSettled(document, "/items/77-old", "77")).toBe(false);
    document.body.innerHTML = ITEM_PAGE();
    expect(R.itemSettled(document, "/items/77-old", "77")).toBe(true);
    document.body.innerHTML = "<p>Page not found</p>";
    expect(R.itemSettled(document, "/items/77-old", "77")).toBe(true);
    document.body.innerHTML = "<div>loading</div>";
    expect(R.itemSettled(document, "/", "77")).toBe(true);
  });

  it("update runs: 10-13 s gap, not counted in the cap; uploads and republishes keep 90-135 s and count", () => {
    expect(R.gapMs("update", 0)).toBe(10000);
    expect(R.gapMs("update", 1)).toBe(13000);
    expect(R.gapMs("create", 0)).toBe(90000);
    expect(R.gapMs("republish", 1)).toBe(135000);
    expect(R.countsInCap("update")).toBe(false);
    expect(R.countsInCap("create") && R.countsInCap("republish")).toBe(true);
  });
});
