import { useEffect, useState } from "react";

type Group = { question: string; times: number };

export type Summary = {
  total: number;
  by_status: Record<string, number>;
  votes: { up: number; down: number };
  median_first_token_ms: number | null;
  unanswered: Group[];
  disliked: Group[];
};

function GroupTable({ title, empty, rows }: { title: string; empty: string; rows: Group[] }) {
  return (
    <section>
      <h2>{title}</h2>
      {rows.length === 0 ? (
        <p className="muted">{empty}</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Question</th>
              <th className="number">Times</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.question}>
                <td>{row.question}</td>
                <td className="number">{row.times}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

export function Insights() {
  const [data, setData] = useState<Summary | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    fetch("/api/insights")
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then(setData)
      .catch(() => setFailed(true));
  }, []);

  const ms = data?.median_first_token_ms;
  return (
    <main>
      <header className="top">
        <h1>Insights</h1>
        <p className="muted">What readers ask, and what the docs do not answer</p>
        <nav>
          <a href="/">Back to the chat</a>
        </nav>
      </header>

      {failed && <p role="alert">Could not load the insights. Is the server running?</p>}
      {!data && !failed && <p className="muted">Loading…</p>}
      {data && (
        <>
          <dl className="stats">
            <div>
              <dt>Questions</dt>
              <dd>{data.total}</dd>
            </div>
            <div>
              <dt>Not answered</dt>
              <dd>{data.by_status.refused ?? 0}</dd>
            </div>
            <div>
              <dt>No citation</dt>
              <dd>{data.by_status.uncited ?? 0}</dd>
            </div>
            <div>
              <dt>Helped, yes / no</dt>
              <dd>
                {data.votes.up} / {data.votes.down}
              </dd>
            </div>
            <div>
              <dt>First word (median)</dt>
              <dd>{ms == null ? "–" : `${(ms / 1000).toFixed(1)} s`}</dd>
            </div>
          </dl>
          <GroupTable
            title="Questions the docs did not answer"
            empty="None yet."
            rows={data.unanswered}
          />
          <GroupTable title="Answers that did not help" empty="No votes yet." rows={data.disliked} />
        </>
      )}
    </main>
  );
}
