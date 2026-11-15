import { Select } from "./ui";
import { useGame } from "../lib/game";

/** Nav game switcher: rendered only when a second game is enabled. */
export default function GameSelect() {
  const { game, games, setGame, showSelector } = useGame();
  if (!showSelector) return null;
  return <div className="w-44"><Select aria-label="Game" value={game} onChange={setGame} options={games.map((g) => ({ value: g.id, label: g.label }))} /></div>;
}
