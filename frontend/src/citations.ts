const CODE = /(```[\s\S]*?(?:```|$)|`[^`\n]*`)/;
const CITATION = /\[(\d+(?:\s*,\s*\d+)*)\]/g;

/**
 * Turn "[1]" into a markdown link to "#source-1", which the UI shows as a button.
 * Code is left alone (`items[1]` is not a citation), and so are unknown numbers.
 */
export function linkCitations(markdown: string, sourceIds: number[]): string {
  return markdown
    .split(CODE)
    .map((part, i) => {
      const isCode = i % 2 === 1; // split() puts the captured code at odd positions
      if (isCode) return part;
      return part.replace(CITATION, (original, group: string) => {
        const ids = group.split(",").map(Number);
        if (!ids.every((id) => sourceIds.includes(id))) return original;
        return ids.map((id) => `[${id}](#source-${id})`).join(" ");
      });
    })
    .join("");
}
