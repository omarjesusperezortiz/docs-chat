export type Source = {
  id: number;
  file: string;
  section: string;
  text: string;
  score: number;
};

/** The backend streams one of these per line. */
export type ChatEvent =
  | { type: "sources"; sources: Source[] }
  | { type: "token"; text: string }
  | { type: "done"; id: number; status: "answered" | "uncited" | "refused"; cited: number[] }
  | { type: "error"; message: string };

export type Vote = 1 | -1 | null;

/** Network chunks can end in the middle of a line, so keep the rest for later. */
export async function* readLines(body: ReadableStream<Uint8Array>) {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let rest = "";
  while (true) {
    const { done, value } = await reader.read();
    rest += done ? decoder.decode() : decoder.decode(value, { stream: true });
    const lines = rest.split("\n");
    rest = lines.pop() ?? "";
    for (const line of lines) if (line) yield line;
    if (done) break;
  }
  if (rest) yield rest;
}

export async function* askDocs(
  api: string,
  question: string,
  signal: AbortSignal,
): AsyncGenerator<ChatEvent> {
  const response = await fetch(`${api}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
    signal,
  });
  if (!response.ok || !response.body) {
    throw new Error(`The server answered with status ${response.status}.`);
  }
  for await (const line of readLines(response.body)) {
    yield JSON.parse(line) as ChatEvent;
  }
}

export async function sendVote(api: string, id: number, vote: Vote) {
  const response = await fetch(`${api}/api/vote`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id, vote }),
  });
  if (!response.ok) throw new Error("The vote was not saved.");
}
