import { useQuery } from "@tanstack/react-query";
import { api, type PublishState } from "../lib/api";

export const PUBLISH_QUEUE_MS = 5000;

/** Where the publish queue is read: every entry (Settings > Data), the entries of one stack, or the entries in some states
 *  (the listing-pack drawer). One hook = one polling rule (5 s, paused while the tab is hidden) and one key family `["publish-queue", ...]`
 *  that `invalidateQueries({ queryKey: ["publish-queue"] })` reaches. The server caps a list at 200 oldest-first rows, so each scope keeps
 *  its own server-side filter instead of filtering one big list in the browser. */
export type QueueScope = { all: true } | { stackId: string } | { states: PublishState[] };

export function usePublishQueue(scope: QueueScope, enabled = true) {
  const key = "stackId" in scope ? ["publish-queue", "stack", scope.stackId] : "states" in scope ? ["publish-queue"] : ["publish-queue", "all"];
  return useQuery({
    queryKey: key, enabled, refetchInterval: enabled ? PUBLISH_QUEUE_MS : false, refetchIntervalInBackground: false,
    queryFn: () => ("stackId" in scope ? api.publishQueue(undefined, scope.stackId) : "states" in scope ? api.publishQueue(scope.states) : api.publishQueue()),
  });
}
