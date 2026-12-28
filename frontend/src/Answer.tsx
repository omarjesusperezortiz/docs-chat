import { useState } from "react";
import Markdown from "react-markdown";
import { linkCitations } from "./citations";
import type { Turn } from "./useChat";

const NOTES: Partial<Record<Turn["status"], string>> = {
  uncited: "This answer cites no source. Check it before you trust it.",
  refused: "No answer in the docs, so no guess.",
  stopped: "Stopped.",
};

type Props = { turn: Turn; onVote: (turn: Turn, value: 1 | -1) => void };

export function Answer({ turn, onVote }: Props) {
  const [openId, setOpenId] = useState<number | null>(null);
  const { answer, sources, status } = turn;
  const open = sources.find((source) => source.id === openId);
  const toggle = (id: number) => setOpenId(id === openId ? null : id);
  // Show what the answer used. If it cites nothing, show everything that was found.
  const shown =
    turn.cited.length > 0 ? sources.filter((s) => turn.cited.includes(s.id)) : sources;

  return (
    <article className="turn">
      <h2>{turn.question}</h2>

      {status === "loading" && !answer && (
        <p className="muted" role="status">
          {sources.length ? "Reading the sources…" : "Searching the docs…"}
        </p>
      )}

      <div className="answer">
        <Markdown
          components={{
            a: ({ href, children }) => {
              const id = Number(href?.match(/^#source-(\d+)$/)?.[1]);
              if (!id) {
                return (
                  <a href={href} target="_blank" rel="noreferrer">
                    {children}
                  </a>
                );
              }
              return (
                <button
                  className="citation"
                  aria-label={`Source ${id}`}
                  aria-expanded={id === openId}
                  onClick={() => toggle(id)}
                >
                  {id}
                </button>
              );
            },
          }}
        >
          {linkCitations(answer, sources.map((s) => s.id))}
        </Markdown>
      </div>

      {NOTES[status] && <p className={`note ${status}`}>{NOTES[status]}</p>}

      {status !== "loading" && status !== "refused" && shown.length > 0 && (
        <div className="sources">
          <span className="muted">{turn.cited.length ? "Sources" : "Closest sections"}</span>
          {shown.map((source) => (
            <button
              key={source.id}
              className="chip"
              aria-expanded={source.id === openId}
              onClick={() => toggle(source.id)}
            >
              <b>{source.id}</b> {source.section}
            </button>
          ))}
        </div>
      )}

      {open && (
        <section className="source" aria-label={`Text of source ${open.id}`}>
          <header>
            <code>{open.file}</code>
            <span className="muted">relevance {Math.round(open.score * 100)}%</span>
          </header>
          <Markdown>{open.text}</Markdown>
        </section>
      )}

      {turn.id !== null && (
        <div className="votes">
          <span className="muted">Did this help?</span>
          <button aria-pressed={turn.vote === 1} onClick={() => onVote(turn, 1)}>
            Yes
          </button>
          <button aria-pressed={turn.vote === -1} onClick={() => onVote(turn, -1)}>
            No
          </button>
        </div>
      )}
    </article>
  );
}
