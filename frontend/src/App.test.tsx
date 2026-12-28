import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "./App";
import type { ChatEvent } from "./api";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const SOURCES: ChatEvent = {
  type: "sources",
  sources: [
    { id: 1, file: "timeouts.md", section: "Timeouts", text: "Default is 5s.", score: 0.9 },
  ],
};

function serverSends(...events: ChatEvent[]) {
  const body = events.map((event) => JSON.stringify(event) + "\n").join("");
  vi.stubGlobal("fetch", vi.fn(async () => new Response(body)));
}

async function ask(question: string) {
  render(<App />);
  await userEvent.type(screen.getByLabelText("Question"), question + "{Enter}");
}

test("clicking a citation shows the source text", async () => {
  serverSends(
    SOURCES,
    { type: "token", text: "Five " },
    { type: "token", text: "seconds [1]." },
    { type: "done", status: "answered", cited: [1] },
  );
  await ask("timeout?");
  await userEvent.click(await screen.findByRole("button", { name: "Source 1" }));
  expect(screen.getByText("Default is 5s.")).toBeTruthy();
  expect(screen.getByText("timeouts.md")).toBeTruthy();
});

test("warns when the answer has no citation", async () => {
  serverSends(
    SOURCES,
    { type: "token", text: "Five seconds." },
    { type: "done", status: "uncited", cited: [] },
  );
  await ask("timeout?");
  expect(await screen.findByText(/cites no source/)).toBeTruthy();
});

test("shows a readable error when the server is down", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new TypeError("failed"))));
  await ask("timeout?");
  expect(await screen.findByText(/Could not reach the server/)).toBeTruthy();
});

test("does not hang when the stream ends early", async () => {
  serverSends(SOURCES, { type: "token", text: "Five" });
  await ask("timeout?");
  expect(await screen.findByText(/cut off/)).toBeTruthy();
});
