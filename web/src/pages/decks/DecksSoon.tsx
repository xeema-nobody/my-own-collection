import { Card } from "../../components/ui";
import { useGame } from "../../lib/game";

/** Decks page of a game that has Deck cards but no deck builder yet (MTG until Step 9d). */
export default function DecksSoon() {
  const { info } = useGame();
  return (
    <Card className="space-y-2">
      <h2 className="font-semibold">Decks are coming soon</h2>
      <p className="text-sm text-muted">
        The {info?.label ?? "game"} deck builder is not built yet. Meanwhile keep the cards you want for decks on the Deck cards page,
        with their own storage places and Own | Selling split.
      </p>
    </Card>);
}
