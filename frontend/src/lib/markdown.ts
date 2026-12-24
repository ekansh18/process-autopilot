// Reads the few kinds of Markdown our own report uses, so that the page shows exactly the file.

export type Block =
  | { kind: "heading"; level: number; text: string }
  | { kind: "text"; text: string }
  | { kind: "list"; items: string[] }
  | { kind: "table"; head: string[]; rows: string[][] };

export function blocks(markdown: string): Block[] {
  const found: Block[] = [];
  for (const line of markdown.split("\n")) {
    const last = found.at(-1);
    const heading = line.match(/^(#{1,3}) (.*)/);
    if (heading) found.push({ kind: "heading", level: heading[1]!.length, text: plainText(heading[2]!) });
    else if (line.startsWith("- ")) {
      if (last?.kind === "list") last.items.push(plainText(line.slice(2)));
      else found.push({ kind: "list", items: [plainText(line.slice(2))] });
    } else if (line.startsWith("|")) {
      const cells = line.slice(1, -1).split(/(?<!\\)\|/).map((c) => plainText(c.trim()));
      if (last?.kind !== "table") found.push({ kind: "table", head: cells, rows: [] });
      else if (!cells.every((c) => /^:?-+:?$/.test(c))) last.rows.push(cells);
    } else if (line.trim()) found.push({ kind: "text", text: plainText(line) });
  }
  return found;
}

/** Without bold marks, and with the signs that were protected in names. */
const plainText = (text: string) => text.replace(/(?<!\\)\*\*/g, "").replace(/\\([\\`*_[\]<>|#])/g, "$1");
