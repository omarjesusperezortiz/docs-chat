import { expect, test } from "vitest";
import { linkCitations } from "./citations";

test("links citations, also grouped ones", () => {
  expect(linkCitations("Yes [1]. And [1, 2].", [1, 2])).toBe(
    "Yes [1](#source-1). And [1](#source-1) [2](#source-2).",
  );
});

test("does not touch code", () => {
  const text = "`a[1]`\n```python\nb[1]\n```";
  expect(linkCitations(text, [1])).toBe(text);
});

test("does not touch code that is still being streamed", () => {
  const text = "```python\nb[1]";
  expect(linkCitations(text, [1])).toBe(text);
});

test("does not link sources that do not exist", () => {
  expect(linkCitations("Yes [9].", [1])).toBe("Yes [9].");
});
