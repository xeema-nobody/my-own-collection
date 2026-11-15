import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, setApiGame, type GameInfo } from "./api";

const KEY = "moc.game";
const DEFAULT = "pokemon";

type Ctx = { game: string; games: GameInfo[]; info: GameInfo | undefined; setGame: (g: string) => void; showSelector: boolean };
const GameCtx = createContext<Ctx>({ game: DEFAULT, games: [], info: undefined, setGame: () => {}, showSelector: false });

const stored = () => { try { return localStorage.getItem(KEY) || DEFAULT; } catch { return DEFAULT; } };

/** Active game (localStorage, validated against `/api/games`). Switching drops every cached query and the page
 *  tree remounts on `key={game}` (see App), so nothing from the other game stays on screen. The nav selector only
 *  shows with two or more enabled games. */
export function GameProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [game, setGameState] = useState(stored);
  setApiGame(game);   // synchronous: children's first requests already carry it
  const games = useQuery({ queryKey: ["games"], queryFn: api.games, staleTime: Infinity });
  const list = games.data?.games ?? [];
  const valid = !games.data || list.some((g) => g.id === game);
  const active = valid ? game : games.data?.default ?? DEFAULT;

  useEffect(() => {
    if (!valid) { setApiGame(active); setGameState(active); try { localStorage.setItem(KEY, active); } catch { /* ignore */ } }
  }, [valid, active]);

  const value = useMemo<Ctx>(() => ({
    game: active, games: list, info: list.find((g) => g.id === active), showSelector: list.length > 1,
    setGame: (g: string) => {
      if (g === active) return;
      setApiGame(g);
      try { localStorage.setItem(KEY, g); } catch { /* ignore */ }
      qc.removeQueries({ predicate: (q) => q.queryKey[0] !== "games" });
      setGameState(g);
    },
  }), [active, list, qc]);
  return <GameCtx.Provider value={value}>{children}</GameCtx.Provider>;
}

export const useGame = () => useContext(GameCtx);
