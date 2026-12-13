import { describe, expect, it } from "vitest";
import { api } from "./api";

// Step 20C: `api` is composed from lib/api/<domain>.ts. This is the key list of the single-file client captured before the split
// (sorted): no call may get lost or renamed. New calls are added here on purpose.
const KEYS = [
    "addOpeningPulls", "addOther", "addSale", "addSealed", "addToCollection", "addWish", "alertEvents", "alertUnread", "alerts",
    "applyPlaceProposals", "availableSets", "breakdown", "bulkAcquired", "bulkRemoveStacks", "bulkRemoveWishes", "bundlePurchase",
    "bundlePurchasePreview", "bundleSale", "bundleSalePreview", "bundles", "candPlaytestAct", "candPlaytestStart", "candPlaytestStats", "card",
    "cardCompare", "cardMatches", "cards", "catalogAudit", "catalogEnrichStatus", "catalogImagesStatus", "clearMatch", "collection",
    "collectionExits", "collectionExitsOf", "collectionFacets", "collectionSummary", "collectionToDeck", "completionSet", "completionSets",
    "confirmMatch", "createAlert", "createPlace", "dailyUpdate", "dailyUpdateCurrent", "deck", "deckCardPatch", "deckCardRemove",
    "deckCardToCollection", "deckCards", "deckCardsBulkAdd", "deckCardsCalculatePrices", "deckCardsFacets", "deckCardsSetCounts", "deckCardsSummary",
    "deckCreate", "deckDissolve", "deckExits", "deckListingCreate", "deckListingDelete", "deckListingPatch", "deckListingQueue",
    "deckListingRedraft", "deckListingSell", "deckListings", "deckPatch", "deckPrices", "deckProposalAccept", "deckPropose", "deckReport",
    "deckSaleSettings", "deckSaleSettingsPut", "deckSetCards", "decks", "deleteAlert", "deleteItem", "deletePhoto", "deletePlace", "deletePlaceRule",
    "deletePreset", "evaluateAlerts", "exportCollectionUrl", "fetchCardPrices", "fetchControl", "fetchPrices", "fetchRetry", "fetchStatus",
    "fetcherStatus", "filters", "findVariants", "games", "history", "importCatalog", "importCollection", "importJaSets", "jaImport",
    "jaImportStatus", "jaSets", "jaSuggest", "jobs", "ledger", "ledgerLine", "listingPack", "listingPackCsvUrl", "listingPhotos", "markAlertsRead", "moveOwnership",
    "moveToPlace", "movers", "mtgAccept", "mtgCommanders", "mtgDeck", "mtgDeckCreate", "mtgDeckDissolve", "mtgDeckPatch", "mtgDeckPool",
    "mtgDeckSetCards", "mtgDecks", "mtgPartners", "mtgPropose", "mysteryAddItems", "mysteryCandidates", "mysteryCreate", "mysteryDissolve",
    "mysteryGet", "mysteryList", "mysteryPatch", "mysteryPhotos", "mysteryPropose", "mysteryQueue", "mysteryRedraft", "mysteryRemoveItems",
    "mysterySettings", "mysterySettingsPut", "openProduct", "openingsReport", "otherEntries", "ownedItems", "patchAlert", "patchPhoto", "patchPlace",
    "patchStack", "patchWish", "photoStats", "photos", "photosZipUrl", "placeCards", "placeProposals", "placeRules", "places", "placesSummary",
    "placesWhere", "playtestAct", "playtestStart", "playtestStats", "popFetch", "popFetchControl", "popFetchCurrent", "popGraders", "popSetConfirm", "portfolio",
    "presets", "priceHistory", "priceMatrix", "priceSources", "publishAct", "publishConfirm", "publishMarkPublished", "publishQueue",
    "publishRemoveVinted", "refreshCardPrice", "refreshPrices", "removeFromCollection", "removeWish", "repointCatalogImages", "reprice",
    "repriceConfirm", "repriceEvaluate", "restoreCatalogImages", "restoreEdit", "retryIncompleteImports", "runCatalogEnrich", "salesReport",
    "savePreset", "scanAdd", "scanAddDeck", "scanCert", "scanCloseSession", "scanEvents", "scanGames", "scanIdentify", "scanLookup", "scanMe",
    "scanPhoto", "scanSearch", "scanSession", "scanStartSession", "scanStatus", "scanUndo", "sealedTypes", "setCopyCondition", "setPlaceRule", "setSale", "setUnitPrice",
    "sets", "snapshot", "stackHistory", "status", "tradePurchases", "tradeReport", "tradeSold", "uploadListingPhoto", "uploadMysteryPhoto",
    "uploadPhoto", "wishlist", "wishlistPrices",
];

const sources = import.meta.glob("./api/*.ts", { query: "?raw", import: "default", eager: true }) as Record<string, string>;

describe("lib/api composition (20C)", () => {
  it("api has exactly the calls of the client before the split", () => {
    expect(Object.keys(api).sort()).toEqual([...KEYS].sort());
    for (const k of Object.keys(api)) expect(typeof (api as Record<string, unknown>)[k]).toBe("function");
  });
  it("domain files import only the http core and the shared types, never a component, page or hook", () => {
    expect(Object.keys(sources).length).toBeGreaterThan(0);
    for (const [file, src] of Object.entries(sources)) {
      const from = [...src.matchAll(/from "([^"]+)"/g)].map((m) => m[1]);
      for (const f of from) expect(["./http", "./types"], `${file} imports ${f}`).toContain(f);
    }
  });
  it("every domain file stays small", () => {
    for (const [file, src] of Object.entries(sources)) expect(src.split("\n").length, file).toBeLessThanOrEqual(200);
  });
});
