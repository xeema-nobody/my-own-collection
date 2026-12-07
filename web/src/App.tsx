import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import Search from "./pages/Search";
import CardDetail from "./pages/CardDetail";
import Collection from "./pages/Collection";
import LegacyCollection from "./pages/LegacyCollection";
import Dashboard from "./pages/Dashboard";
import Places from "./pages/Places";
import Sets from "./pages/Sets";
import Settings from "./pages/Settings";
import Wishlist from "./pages/Wishlist";
import DeckCards from "./pages/DeckCards";
import Decks from "./pages/Decks";
import Alerts from "./pages/Alerts";
import NotFound from "./pages/NotFound";
import Scan from "./pages/Scan";
import ScanToast from "./components/scan/ScanToast";
import ErrorBoundary from "./components/ErrorBoundary";
import Reprice from "./pages/Reprice";
import DecksSoon from "./pages/DecksSoon";
import { useGame } from "./lib/game";

import AppShell from "./app/AppShell";
import { LEGACY_REDIRECTS } from "./app/sections";

/** Old URL -> new URL, keeping query string and hash. */
function Redirect({ to }: { to: string }) {
  const { search, hash } = useLocation();
  return <Navigate to={`${to}${search}${hash}`} replace />;
}

export default function App() {
  // The phone page is its own shell: no laptop nav, and none of the laptop's background polling (the phone may
  // only reach /api/scan/*).
  const loc = useLocation();
  const { game, info } = useGame();
  const decks = info?.decks ?? true;                    // the deck builder exists (Pokémon; MTG from Step 9d)
  const deckCards = info?.deck_cards ?? decks;           // the Deck cards inventory exists (Pokémon, MTG)
  if (loc.pathname.startsWith("/scan")) return <ErrorBoundary><Scan key={game} /></ErrorBoundary>;
  return (
    <>
    <AppShell flags={{ decks, deckCards }}>
      <ErrorBoundary key={game}><Routes>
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
        <Route path="/trade/listings" element={<Reprice />} />
        <Route path="/alerts" element={<Alerts />} />
        <Route path="/settings" element={<Settings />} />
        {LEGACY_REDIRECTS.map(([from, to]) => <Route key={from} path={from} element={<Redirect to={to} />} />)}
        <Route path="*" element={<NotFound />} />
      </Routes></ErrorBoundary>
    </AppShell>
    <ScanToast key={game} />
    </>
  );
}
