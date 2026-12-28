import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { Insights, type Summary } from "./Insights";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const SUMMARY: Summary = {
  total: 5,
  by_status: { answered: 3, refused: 2 },
  votes: { up: 1, down: 0 },
  median_first_token_ms: 1240,
  unanswered: [{ question: "Does it support HTTP/3?", times: 2 }],
  disliked: [],
};

test("shows the questions the docs did not answer", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => Response.json(SUMMARY)));
  render(<Insights />);
  expect(await screen.findByText("Does it support HTTP/3?")).toBeTruthy();
  expect(screen.getByText("1.2 s")).toBeTruthy();
  expect(screen.getByText("No votes yet.")).toBeTruthy();
});

test("says so when the server fails", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response("", { status: 500 })));
  render(<Insights />);
  expect(await screen.findByRole("alert")).toBeTruthy();
});
