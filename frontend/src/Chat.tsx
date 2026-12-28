import { type FormEvent, type RefObject, useEffect, useRef, useState } from "react";
import { Answer } from "./Answer";
import { useChat } from "./useChat";

type Props = { api: string; examples: string[]; inputRef?: RefObject<HTMLInputElement | null> };

/** Examples, answers and the question box. Used by the page and by the widget. */
export function Chat({ api, examples, inputRef }: Props) {
  const { turns, busy, ask, vote, stop } = useChat(api);
  const [draft, setDraft] = useState("");
  const bottom = useRef<HTMLDivElement>(null);
  const last = turns.at(-1);

  // Follow the answer while it is written, but do not jump when the reader votes.
  useEffect(() => {
    bottom.current?.scrollIntoView?.({ block: "end" });
  }, [last?.key, last?.answer, last?.status]);

  function submit(event: FormEvent) {
    event.preventDefault();
    const question = draft.trim();
    if (!question || busy) return;
    setDraft("");
    ask(question);
  }

  return (
    <>
      {turns.length === 0 && (
        <div className="examples">
          <p className="muted">Try one of these:</p>
          {examples.map((example) => (
            <button key={example} className="example" onClick={() => ask(example)}>
              {example}
            </button>
          ))}
        </div>
      )}

      {turns.map((turn) => (
        <Answer key={turn.key} turn={turn} onVote={vote} />
      ))}
      <div ref={bottom} />

      <form onSubmit={submit}>
        <input
          ref={inputRef}
          aria-label="Question"
          placeholder="Ask a question…"
          maxLength={500}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
        />
        {busy ? (
          <button type="button" onClick={stop}>
            Stop
          </button>
        ) : (
          <button type="submit" disabled={!draft.trim()}>
            Ask
          </button>
        )}
      </form>
    </>
  );
}
