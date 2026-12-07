import PublishQueueView from "../../components/collection/PublishQueue";
import { Section } from "../../components/ui";

/** Trade > Queue: the Vinted publish queue (was Settings > Data). */
export default function Queue() {
  return <Section title="Vinted publish queue"><PublishQueueView /></Section>;
}
