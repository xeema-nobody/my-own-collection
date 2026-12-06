from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    mongo_url: str = "mongodb://localhost:27017"
    mongo_db: str = "owncollection"
    cors_origins: str = "http://localhost:5180"
    # Host headers the API answers to (DNS-rebinding guard); the FE and healthcheck use localhost
    allowed_hosts: str = "localhost,127.0.0.1"
    base_currency: str = "EUR"
    # catalog + aggregate price source: tcgdex (default since 2026-11) | pokemontcg (rollback; its keys expire 2027-03-01)
    catalog_provider: str = "tcgdex"
    tcgdex_base_url: str = "https://api.tcgdex.net/v2/en"
    scryfall_base_url: str = "https://api.scryfall.com"
    pokemontcg_api_key: str = ""
    pokemontcg_base_url: str = "https://api.pokemontcg.io/v2"
    pricecharting_token: str = ""
    fetcher_url: str = "http://host.docker.internal:8110"
    scheduler_enabled: bool = False
    price_refresh_cron: str = "0 4 * * *"
    price_fetch_cron: str = "30 4 * * *"
    snapshot_cron: str = "0 6 * * *"
    catalog_import_cron: str = "0 3 * * 0"
    alert_prune_cron: str = "30 6 * * *"
    # max cards per scheduled scraped fetch; stalest first, the rest resumes next run
    scheduler_fetch_cap: int = 300
    # fetch one catalog price in the background when a card without prices joins the collection / wishlist
    price_on_add: bool = True
    # include wishlisted cards in the scheduled scraped fetch (false = collection only)
    scheduler_fetch_wishlist: bool = True
    # read alert events older than this many days are deleted by the scheduler; 0 keeps them all
    alert_events_keep_days: int = 90
    # Step 6d reprice: suggested asking price = market x (1 + markup); inbox event when market and asking differ by >= threshold
    reprice_markup_pct: int = 10
    reprice_threshold_pct: int = 5
    # alt.xyz sold-list pages read per card (page 1 + more while listings stay inside the sold window)
    altxyz_max_pages: int = 3
    # ...and no sale older than this many days is kept: stale sales skew toward lower values
    altxyz_max_age_days: int = 180
    # valuation (D-A): sold beats aggregate when >= sold_min_sales sales in the window
    sold_min_sales: int = 3
    sold_window_days: int = 90
    sold_sample: int = 10
    # Step 11 grading upside (Singles): fee per card incl. shipping (cents), minimum net at grade 9 to be
    # "worth grading" (cents), default grader. The UI can override fee / company per session.
    grading_fee_cents: int = 2500
    grading_min_net_cents: int = 500
    grading_default_company: str = "PSA"
    # opening report: a pulled copy worth at least this (base-currency cents) counts as a hit
    opening_hit_threshold_cents: int = 500
    # order of trust for aggregate (market) prices; Cardmarket catalog figure can be months stale
    preferred_sources: str = "pricecharting,tcgplayer,cardmarket_web,cardmarket,altxyz"
    # market points older than this are only used when no fresher source has the grade
    market_max_age_days: int = 180
    # a source this many % away from the median of all sources is flagged (needs >= 3 sources)
    outlier_pct: int = 40
    # seconds the whole-collection valuation is cached in memory (writers also drop it); 0 = off
    valuation_cache_ttl: int = 60
    # Step 17G: a background price / catalog write (soft bump) is served from rows at most this many seconds old, so a job
    # writing 500 cards costs about one rebuild per interval, not one per page load. A user edit (hard bump) is always immediate. 0 = always rebuild.
    valuation_min_rebuild_s: int = 20
    # Phone scanning over the tailnet (docs/architecture.md "Phone scanning"). Empty secret = phone mode off:
    # a request carrying X-Moc-Gate is then refused. Set by scripts/lan.sh in lan/lan.env, never in .env.
    lan_gate_secret: str = ""
    # exact https origin of the tailnet host the phone uses (Origin guard, phone mode only)
    lan_origin: str = ""
    # Tailscale login the Caddy gate accepts; shown on the laptop, enforced by Caddy
    lan_login: str = ""
    # card name reader: tesseract (local, no network)
    ocr_provider: str = "tesseract"
    tesseract_cmd: str = "tesseract"
    scan_max_image_mb: int = 8
    scan_event_keep_days: int = 7
    # photos kept on a stack (docs/decisions.md "Photos on stacks"): stored JPEG long side / quality, thumb size
    photo_max_per_stack: int = 12
    # Chrome extension that works the Vinted publish queue (extension/, pinned id via the manifest key)
    extension_origins: str = "chrome-extension://bimomfclaapdbjclnekkhegdlpjcnnkb"
    publish_dir: str = "/code/publish_tmp"  # temp photo folders for the Vinted publish queue (host: ./publish_tmp)
    photo_max_side: int = 1600
    photo_quality: int = 80
    photo_thumb_side: int = 320
    # Game selector (docs/architecture.md "Games"): MTG pages and data stay off until its catalog exists (Step 9)
    mtg_enabled: bool = False


settings = Settings()


# --- Games: one database, every game-scoped doc carries `game`; cards keep `tcg` (same value as the game id).
DEFAULT_GAME = "pokemon"
# decks = a deck builder exists for this game; deck_kind = which one (pokemon: 60 cards + energy + selling, commander: Step 9d);
# deck_cards = the Deck cards inventory (cards kept for decks, Own | Selling, places) exists for this game
GAMES: dict[str, dict] = {
    "pokemon": {"label": "Pokémon", "decks": True, "deck_cards": True, "deck_kind": "pokemon"},
    "mtg": {"label": "Magic: The Gathering", "decks": True, "deck_cards": True, "deck_kind": "commander"},
}
# Names used in listing text and the Vinted brand field
TCG_NAMES = {"pokemon": "Pokémon TCG", "mtg": "Magic: The Gathering"}
BRANDS = {"pokemon": "Pokémon", "mtg": "Magic: The Gathering"}
# Shown greyed in the selector ("soon"): no data, no behaviour behind them
PLANNED_GAMES: list[dict] = [
    {"id": "yugioh", "label": "Yu-Gi-Oh!"}, {"id": "lorcana", "label": "Disney Lorcana"},
    {"id": "onepiece", "label": "One Piece Card Game"}, {"id": "fab", "label": "Flesh and Blood"},
    {"id": "digimon", "label": "Digimon Card Game"}, {"id": "swu", "label": "Star Wars: Unlimited"},
]
_extra_games: dict[str, dict] = {}   # test hook: register_game() adds a fake second game


def enabled_games() -> dict[str, dict]:
    out = {k: v for k, v in GAMES.items() if k == DEFAULT_GAME or (k == "mtg" and settings.mtg_enabled)}
    return {**out, **_extra_games}


def register_game(game_id: str, label: str = "Fake", decks: bool = False, deck_cards: bool | None = None) -> None:
    _extra_games[game_id] = {"label": label, "decks": decks, "deck_cards": decks if deck_cards is None else deck_cards, "deck_kind": "pokemon"}


def unregister_game(game_id: str) -> None:
    _extra_games.pop(game_id, None)
