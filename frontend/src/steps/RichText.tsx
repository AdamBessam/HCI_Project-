// Formatted text in the tutor panel. No Markdown library: two small renderers.
//
// HintText (the stored hints, shown exactly as written, see README "Writing hints"):
//   ```code block```  -> monospace block (an optional first line like "python" is dropped)
//   `inline code`     -> monospace
//   line breaks are kept
//
// Markdown (the chatbot's replies, SPEC §3.2), the same plus:
//   **bold**, "- item" / "* item" lists, "1. item" lists, "# heading" lines, blank lines between paragraphs.
// A reply that is still arriving may have an unclosed ``` : the rest is shown as code until it closes.

import type { ReactNode } from "react";

import { highlight } from "../highlight";

/** Splits text on ``` : odd positions are code blocks. */
function codeBlocks(text: string, renderText: (piece: string, key: number) => ReactNode): ReactNode[] {
  return text.split("```").map((piece, position) => {
    if (position % 2 === 0) return renderText(piece, position);
    const code = piece.replace(/^[a-z]*\n/, "").replace(/\n$/, "");
    return (
      <pre key={position} className="hint-code">
        {highlight(code)}
      </pre>
    );
  });
}

/** `code` and, when `bold` is true, **bold**. */
function inline(text: string, bold: boolean): ReactNode[] {
  return text.split("`").map((part, i) => {
    if (i % 2 === 1) return <code key={i}>{part}</code>;
    if (!bold) return part;
    return part.split("**").map((piece, j) => (j % 2 === 1 ? <strong key={`${i}-${j}`}>{piece}</strong> : piece));
  });
}

export function HintText({ text }: { text: string }) {
  return (
    <>
      {codeBlocks(text, (piece, key) =>
        piece.trim() === "" ? null : (
          <p key={key} className="hint-text">
            {inline(piece.trim(), false)}
          </p>
        ),
      )}
    </>
  );
}

/** A problem statement: one line per part ("**Task:** ..."), with **bold** and `code`. */
export function StatementText({ text }: { text: string }) {
  return (
    <div className="statement">
      {text.split("\n").map((line, i) => (line.trim() === "" ? null : <p key={i}>{inline(line.trim(), true)}</p>))}
    </div>
  );
}

export function Markdown({ text }: { text: string }) {
  return <>{codeBlocks(text, (piece, key) => <MarkdownBlocks key={key} text={piece} />)}</>;
}

/** Paragraphs, lists and headings of a piece of text without code blocks. */
function MarkdownBlocks({ text }: { text: string }) {
  const blocks: ReactNode[] = [];
  let paragraph: string[] = [];
  let list: { ordered: boolean; items: string[] } | null = null;

  const endParagraph = () => {
    if (paragraph.length > 0) {
      blocks.push(
        <p key={blocks.length} className="hint-text">
          {inline(paragraph.join("\n"), true)}
        </p>,
      );
    }
    paragraph = [];
  };
  const endList = () => {
    if (list) {
      const items = list.items.map((item, i) => <li key={i}>{inline(item, true)}</li>);
      blocks.push(list.ordered ? <ol key={blocks.length}>{items}</ol> : <ul key={blocks.length}>{items}</ul>);
    }
    list = null;
  };

  for (const line of text.split("\n")) {
    const bullet = line.match(/^\s*[-*]\s+(.*)$/);
    const numbered = line.match(/^\s*\d+[.)]\s+(.*)$/);
    const heading = line.match(/^\s*#{1,6}\s+(.*)$/);
    if (bullet || numbered) {
      endParagraph();
      const ordered = numbered !== null;
      if (list && list.ordered !== ordered) endList();
      list = list ?? { ordered, items: [] };
      list.items.push((bullet ?? numbered)![1]);
    } else if (heading) {
      endParagraph();
      endList();
      blocks.push(
        <p key={blocks.length} className="md-heading">
          {inline(heading[1], true)}
        </p>,
      );
    } else if (line.trim() === "") {
      endParagraph();
      endList();
    } else {
      endList();
      paragraph.push(line);
    }
  }
  endParagraph();
  endList();
  return <>{blocks}</>;
}
