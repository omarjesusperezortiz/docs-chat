import { Chat } from "./Chat";

const EXAMPLES = [
  "What are the four kinds of timeout?",
  "How do I make HTTPX ignore environment variables?",
  "How do I bake sourdough bread?",
];

export function App() {
  return (
    <main>
      <header className="top">
        <h1>docs-chat</h1>
        <p className="muted">Answers from the HTTPX docs, with sources</p>
        <nav>
          <a href="/insights.html">Insights</a> <a href="/widget-demo.html">Widget demo</a>
        </nav>
      </header>
      <Chat api="" examples={EXAMPLES} />
    </main>
  );
}
