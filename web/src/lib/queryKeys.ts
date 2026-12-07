/** Root keys of the react-query cache. One place, so a rename or a new screen cannot drift from the invalidation groups. */
export const QK = {
  collection: "collection", dashboard: "dashboard", exits: "exits", sales: "sales", bundles: "bundles", trade: "trade",
  deckCards: "deck-cards", decks: "decks", places: "places", wishlist: "wishlist", alerts: "alerts", jobs: "jobs",
  publishQueue: "publish-queue", mystery: "mystery", openings: "openings", cards: "cards", card: "card", stackHistory: "stack-history",
  sets: "sets", jaSets: "ja-sets", filters: "filters", deckData: "deck-data", cardImages: "card-images",
} as const;
