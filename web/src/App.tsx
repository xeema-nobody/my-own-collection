import { Suspense, lazy } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Skeleton } from "./components/ui";
const Search = lazy(() => import("./pages/catalog/Search"));
const CardDetail = lazy(() => import("./pages/catalog/CardDetail"));
const Collection = lazy(() => import("./pages/collection/Collection"));
import LegacyCollection from "./pages/collection/LegacyCollection";
const Dashboard = lazy(() => import("./pages/overview/Dashboard"));
const Places = lazy(() => import("./pages/collection/Places"));
const Sets = lazy(() => import("./pages/catalog/Sets"));
const Settings = lazy(() => import("./pages/settings/Settings"));
const Wishlist = lazy(() => import("./pages/collection/Wishlist"));
const DeckCards = lazy(() => import("./pages/decks/DeckCards"));
const Decks = lazy(() => import("./pages/decks/Decks"));
const Alerts = lazy(() => import("./pages/overview/Alerts"));
import NotFound from "./pages/NotFound";
const Scan = lazy(() => import("./pages/scan/Scan"));
import ScanToast from "./components/scan/ScanToast";
import ErrorBoundary from "./components/ErrorBoundary";
const Reprice = lazy(() => import("./pages/trade/Reprice"));
const DecksSoon = lazy(() => import("./pages/decks/DecksSoon"));
import { useGame } from "./lib/game";

const TradeOverview = lazy(() => import("./pages/trade/Overview"));
const Sold = lazy(() => import("./pages/trade/Sold"));
const Bought = lazy(() => import("./pages/trade/Bought"));
const Queue = lazy(() => import("./pages/trade/Queue"));
const Ledger = lazy(() => import("./pages/trade/Ledger"));
const Portfolio = lazy(() => import("./pages/overview/Portfolio"));
import AppShell from "./app/AppShell";
import { LEGACY_REDIRECTS } from "./app/sections";

/** Old URL -> new URL, keeping query string and hash. */
function Redirect({ to }: { to: string }) {
  const { search, hash } = useLocation();
  return <Navigate to={`${to}${search}${hash}`} replace />;
}

/** Settings > Data used to hold the sales, the sold history and the Vinted queue: old links with their hash go to Trade. */
const MOVED_FROM_DATA: Record<string, string> = { "#sales": "/trade/sold", "#sold": "/trade/sold", "#exits": "/trade/sold", "#queue": "/trade/queue", "#publish-queue": "/trade/queue", "#vinted": "/trade/queue" };
function SettingsRoute() {
  const { search, hash } = useLocation();
  const to = new URLSearchParams(search).get("tab") === "data" ? MOVED_FROM_DATA[hash.toLowerCase()] : undefined;
  return to ? <Navigate to={to} replace /> : <Settings />;
}

export default function App() {
  // The phone page is its own shell: no laptop nav, and none of the laptop's background polling (the phone may
  // only reach /api/scan/*).
  const loc = useLocation();
  const { game, info } = useGame();
  const decks = info?.decks ?? true;                    // the deck builder exists (Pokémon; MTG from Step 9d)
  const deckCards = info?.deck_cards ?? decks;           // the Deck cards inventory exists (Pokémon, MTG)
  if (loc.pathname.startsWith("/scan")) return <ErrorBoundary><Suspense fallback={null}><Scan key={game} /></Suspense></ErrorBoundary>;
  return (
    <>
    <AppShell flags={{ decks, deckCards }}>
      <ErrorBoundary key={game}><Suspense fallback={<Skeleton className="h-40" />}><Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/catalog" element={<Search />} />
        <Route path="/catalog/sets" element={<Sets />} />
        <Route path="/cards/:id" element={<CardDetail />} />
        <Route path="/collection/slabs" element={<Collection kind="slabs" />} />
        <Route path="/collection/singles" element={<Collection kind="singles" />} />
        <Route path="/collection/sealed" element={<Collection kind="sealed" />} />
        <Route path="/collection/others" element={<Collection kind="other" />} />
        <Route path="/collection/wishlist" element={<Wishlist />} />
        <Route path="/collection/places" element={<Places />} />
        <Route path="/collection" element={<LegacyCollection />} />
        {deckCards && <Route path="/decks/cards" element={<DeckCards />} />}
        {decks && <Route path="/decks" element={<Decks />} />}
        {decks && <Route path="/decks/:id" element={<Decks />} />}
        {deckCards && !decks && <Route path="/decks/*" element={<DecksSoon />} />}
        <Route path="/trade" element={<TradeOverview />} />
        <Route path="/trade/sold" element={<Sold />} />
        <Route path="/trade/bought" element={<Bought />} />
        <Route path="/trade/ledger" element={<Ledger />} />
        <Route path="/portfolio" element={<Portfolio />} />
        <Route path="/trade/listings" element={<Reprice />} />
        <Route path="/trade/queue" element={<Queue />} />
        <Route path="/alerts" element={<Alerts />} />
        <Route path="/settings" element={<SettingsRoute />} />
        {LEGACY_REDIRECTS.map(([from, to]) => <Route key={from} path={from} element={<Redirect to={to} />} />)}
        <Route path="*" element={<NotFound />} />
      </Routes></Suspense></ErrorBoundary>
    </AppShell>
    <ScanToast key={game} />
    </>
  );
}
