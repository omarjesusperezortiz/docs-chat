import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { Widget } from "./Widget";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const show = () => render(<Widget api="https://api.example.com" title="Ask us" examples={[]} />);

test("opens with the cursor in the question box, and Escape closes it", async () => {
  show();
  expect(screen.queryByRole("dialog")).toBeNull();
  const launcher = screen.getByRole("button", { name: "Ask AI" });
  await userEvent.click(launcher);
  expect(document.activeElement).toBe(screen.getByLabelText("Question"));
  await userEvent.keyboard("{Escape}");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(document.activeElement).toBe(launcher);
});

test("calls the server it came from and keeps the conversation when closed", async () => {
  const body = JSON.stringify({ type: "token", text: "Hello" }) + "\n";
  const fetch = vi.fn(async (_url: string) => new Response(body));
  vi.stubGlobal("fetch", fetch);
  show();
  await userEvent.click(screen.getByRole("button", { name: "Ask AI" }));
  await userEvent.type(screen.getByLabelText("Question"), "hi{Enter}");
  expect(fetch.mock.calls[0]?.[0]).toBe("https://api.example.com/api/chat");
  await userEvent.keyboard("{Escape}");
  await userEvent.click(screen.getByRole("button", { name: "Ask AI" }));
  expect(screen.getByRole("heading", { name: "hi" })).toBeTruthy();
});
