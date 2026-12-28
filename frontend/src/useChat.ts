import { useRef, useState } from "react";
import { askDocs, type ChatEvent, sendVote, type Source, type Vote } from "./api";

export type Turn = {
  key: number;
  id: number | null; // given by the server when the answer is complete
  question: string;
  answer: string;
  sources: Source[];
  cited: number[];
  status: "loading" | "answered" | "uncited" | "refused" | "error" | "stopped";
  vote: Vote;
};

/** Apply one backend event to the turn it belongs to. */
function applyEvent(turn: Turn, event: ChatEvent): Turn {
  switch (event.type) {
    case "sources":
      return { ...turn, sources: event.sources };
    case "token":
      return { ...turn, answer: turn.answer + event.text };
    case "done":
      return { ...turn, id: event.id, status: event.status, cited: event.cited };
    case "error":
      return { ...turn, status: "error", answer: event.message };
  }
}

/** The conversation, shared by the full page and the widget. */
export function useChat(api: string) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const controller = useRef<AbortController | null>(null);
  const nextKey = useRef(0);
  const busy = turns.at(-1)?.status === "loading";

  const update = (key: number, change: (turn: Turn) => Turn) =>
    setTurns((all) => all.map((turn) => (turn.key === key ? change(turn) : turn)));

  async function ask(question: string) {
    if (!question || busy) return;
    const key = nextKey.current++;
    const abort = new AbortController();
    controller.current = abort;
    setTurns((all) => [
      ...all,
      {
        key,
        id: null,
        question,
        answer: "",
        sources: [],
        cited: [],
        status: "loading",
        vote: null,
      },
    ]);

    try {
      for await (const event of askDocs(api, question, abort.signal)) {
        update(key, (turn) => applyEvent(turn, event));
      }
      // The connection closed before the "done" event.
      update(key, (turn) =>
        turn.status === "loading"
          ? { ...turn, status: "error", answer: "The answer was cut off. Try again." }
          : turn,
      );
    } catch {
      update(key, (turn) =>
        abort.signal.aborted
          ? { ...turn, status: "stopped" }
          : { ...turn, status: "error", answer: "Could not reach the server. Is it running?" },
      );
    }
  }

  /** Voting the same way twice removes the vote. */
  async function vote(turn: Turn, value: 1 | -1) {
    if (turn.id === null) return;
    const next = turn.vote === value ? null : value;
    update(turn.key, (t) => ({ ...t, vote: next }));
    try {
      await sendVote(api, turn.id, next);
    } catch {
      update(turn.key, (t) => ({ ...t, vote: turn.vote })); // not saved, so do not show it
    }
  }

  return { turns, busy, ask, vote, stop: () => controller.current?.abort() };
}
