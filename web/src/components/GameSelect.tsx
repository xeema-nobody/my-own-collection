import { Select } from "./ui";
import { useGame } from "../lib/game";

/** Nav game switcher: enabled games plus the planned ones, greyed with "soon" (nothing behind them yet). */
export default function GameSelect() {
  const { game, games, planned, setGame, showSelector } = useGame();
  if (!showSelector) return null;
  const options = [
    ...games.map((g) => ({ value: g.id, label: g.label })),
    ...planned.map((g) => ({ value: g.id, label: `${g.label} (soon)`, disabled: true })),
  ];
  return <div className="w-52"><Select aria-label="Game" value={game} onChange={setGame} options={options} /></div>;
}
