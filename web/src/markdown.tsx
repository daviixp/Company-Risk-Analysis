import { Fragment, type ReactNode } from "react";

// A deliberately tiny Markdown renderer for the engine's deterministic memo: headings, bullets, quotes,
// **bold**, *italic*, `code`. It builds React elements (never innerHTML), so nothing in the text can inject markup.

export type Block =
  | { type: "h"; level: number; text: string }
  | { type: "ul"; items: string[] }
  | { type: "quote"; text: string }
  | { type: "p"; text: string };

export function parse(md: string): Block[] {
  const blocks: Block[] = [];
  for (const raw of md.split("\n")) {
    const line = raw.trimEnd();
    if (!line.trim()) continue;
    const h = /^(#{1,4})\s+(.*)$/.exec(line);
    if (h) blocks.push({ type: "h", level: h[1].length, text: h[2] });
    else if (/^\s*-\s+/.test(line)) {
      const item = line.replace(/^\s*-\s+/, "");
      const last = blocks[blocks.length - 1];
      if (last?.type === "ul") last.items.push(item);
      else blocks.push({ type: "ul", items: [item] });
    } else if (line.startsWith(">")) blocks.push({ type: "quote", text: line.replace(/^>\s?/, "") });
    else blocks.push({ type: "p", text: line });
  }
  return blocks;
}

export function inline(text: string, renderCode?: (code: string) => ReactNode): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g;
  let last = 0, m: RegExpExecArray | null, i = 0;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const t = m[0];
    if (t.startsWith("**")) out.push(<strong key={i++}>{t.slice(2, -2)}</strong>);
    else if (t.startsWith("`")) out.push(<Fragment key={i++}>{renderCode ? renderCode(t.slice(1, -1)) : <code>{t.slice(1, -1)}</code>}</Fragment>);
    else out.push(<em key={i++}>{t.slice(1, -1)}</em>);
    last = m.index + t.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

export function Markdown({ source, skipTitle = false, renderCode }: {
  source: string; skipTitle?: boolean; renderCode?: (code: string) => ReactNode;
}) {
  const blocks = parse(source).filter((b, i) => !(skipTitle && i === 0 && b.type === "h"));
  return (
    <>
      {blocks.map((b, i) => {
        if (b.type === "h") return b.level <= 2 ? <h3 key={i}>{inline(b.text, renderCode)}</h3> : <h4 key={i}>{inline(b.text, renderCode)}</h4>;
        if (b.type === "ul") return <ul key={i}>{b.items.map((it, j) => <li key={j}>{inline(it, renderCode)}</li>)}</ul>;
        if (b.type === "quote") return <blockquote key={i}>{inline(b.text, renderCode)}</blockquote>;
        return <p key={i}>{inline(b.text, renderCode)}</p>;
      })}
    </>
  );
}
