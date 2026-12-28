import { expect, test } from "vitest";
import { readLines } from "./api";

function streamOf(...chunks: Uint8Array[]) {
  return new ReadableStream<Uint8Array>({
    start(controller) {
      chunks.forEach((chunk) => controller.enqueue(chunk));
      controller.close();
    },
  });
}

async function collect(stream: ReadableStream<Uint8Array>) {
  const lines: string[] = [];
  for await (const line of readLines(stream)) lines.push(line);
  return lines;
}

test("joins lines and characters that were cut between network chunks", async () => {
  const bytes = new TextEncoder().encode("first é\nsecond\n");
  const cut = 7; // in the middle of the two bytes of "é"
  const lines = await collect(streamOf(bytes.slice(0, cut), bytes.slice(cut)));
  expect(lines).toEqual(["first é", "second"]);
});

test("returns a last line that has no line break", async () => {
  expect(await collect(streamOf(new TextEncoder().encode("a\nb")))).toEqual(["a", "b"]);
});
