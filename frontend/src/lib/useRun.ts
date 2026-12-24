import { useEffect, useState } from "react";
import { follow } from "./api.ts";
import { statusOf } from "./story.ts";
import type { RunEvent, Status } from "./types.ts";

/** The events of a live run, as they arrive. */
export function useRun(id: string | undefined): { events: RunEvent[]; status: Status } {
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [over, setOver] = useState(false);
  useEffect(() => {
    setEvents([]);
    setOver(false);
    if (!id) return;
    return follow(
      id,
      (event) => setEvents((known) => (known.length < event.seq ? [...known, event] : known)),
      () => setOver(true),
    );
  }, [id]);
  return { events, status: statusOf(events, over) };
}
