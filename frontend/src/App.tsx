import { type FormEvent, useEffect, useRef, useState } from "react";
import { Answer, type Turn } from "./Answer";
import { askDocs, type ChatEvent } from "./api";

const EXAMPLES = [
  "What are the four kinds of timeout?",
  "How do I make HTTPX ignore environment variables?",
  "How do I bake sourdough bread?",
];

/** Apply one backend event to the turn it belongs to. */
function applyEvent(turn: Turn, event: ChatEvent): Turn {
  switch (event.type) {
    case "sources":
      return { ...turn, sources: event.sources };
    case "token":
      return { ...turn, answer: turn.answer + event.text };
    case "done":
      return { ...turn, status: event.status, cited: event.cited };
    case "error":
      return { ...turn, status: "error", answer: event.message };
  }
}

export function App() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState("");
  const controller = useRef<AbortController | null>(null);
  const bottom = useRef<HTMLDivElement>(null);
  const busy = turns.at(-1)?.status === "loading";

  useEffect(() => {
    bottom.current?.scrollIntoView?.({ block: "end" });
  }, [turns]);

  async function ask(question: string) {
    if (!question || busy) return;
    const id = Date.now();
    const update = (change: (turn: Turn) => Turn) =>
      setTurns((all) => all.map((turn) => (turn.id === id ? change(turn) : turn)));

    const abort = new AbortController();
    controller.current = abort;
    setDraft("");
    setTurns((all) => [
      ...all,
      { id, question, answer: "", sources: [], cited: [], status: "loading" },
    ]);

    try {
      for await (const event of askDocs(question, abort.signal)) {
        update((turn) => applyEvent(turn, event));
      }
      // The connection closed before the "done" event.
      update((turn) =>
        turn.status === "loading"
          ? { ...turn, status: "error", answer: "The answer was cut off. Try again." }
          : turn,
      );
    } catch {
      update((turn) =>
        abort.signal.aborted
          ? { ...turn, status: "stopped" }
          : { ...turn, status: "error", answer: "Could not reach the server. Is it running?" },
      );
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    ask(draft.trim());
  }

  return (
    <main>
      <header className="top">
        <h1>docs-chat</h1>
        <p className="muted">Answers from the HTTPX docs, with sources</p>
      </header>

      {turns.length === 0 && (
        <div className="examples">
          <p className="muted">Try one of these:</p>
          {EXAMPLES.map((example) => (
            <button key={example} className="example" onClick={() => ask(example)}>
              {example}
            </button>
          ))}
        </div>
      )}

      {turns.map((turn) => (
        <Answer key={turn.id} turn={turn} />
      ))}
      <div ref={bottom} />

      <form onSubmit={submit}>
        <input
          aria-label="Question"
          placeholder="Ask about HTTPX…"
          maxLength={500}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
        />
        {busy ? (
          <button type="button" onClick={() => controller.current?.abort()}>
            Stop
          </button>
        ) : (
          <button type="submit" disabled={!draft.trim()}>
            Ask
          </button>
        )}
      </form>
    </main>
  );
}
