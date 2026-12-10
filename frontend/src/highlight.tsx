// Python syntax colours, like a code editor (DESIGN.md §2). No library: a small tokenizer that is enough for the
// short functions of the study. Used for the problem code, the example, the hints and the chat's code blocks, so
// all three tutor versions show code the same way. The colours are --color-syntax-* in tokens.css.

import type { ReactNode } from "react";

const KEYWORDS = new Set([
  "and", "as", "assert", "async", "await", "break", "class", "continue", "def", "del", "elif", "else", "except",
  "finally", "for", "from", "global", "if", "import", "in", "is", "lambda", "nonlocal", "not", "or", "pass", "raise",
  "return", "try", "while", "with", "yield",
]);
const CONSTANTS = new Set(["True", "False", "None"]);
const BUILTINS = new Set([
  "abs", "all", "any", "bool", "dict", "enumerate", "filter", "float", "int", "len", "list", "map", "max", "min",
  "print", "range", "reversed", "round", "set", "sorted", "str", "sum", "tuple", "zip",
]);

// One alternative per kind of token, tried in this order at each position.
const TOKEN = new RegExp(
  [
    /(#[^\n]*)/.source, // 1 comment
    /([rbfRBF]{0,2}(?:"""[\s\S]*?(?:"""|$)|'''[\s\S]*?(?:'''|$)|"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?))/.source, // 2 string
    /(\b\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?\b)/.source, // 3 number
    /([A-Za-z_]\w*)/.source, // 4 name
  ].join("|"),
  "g",
);

type Kind = "comment" | "string" | "number" | "keyword" | "constant" | "builtin" | "function" | "definition";

function span(kind: Kind, text: string, key: number): ReactNode {
  return (
    <span key={key} className={`tok-${kind}`}>
      {text}
    </span>
  );
}

/** The code as plain text and coloured spans. */
export function highlight(code: string): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  let previousWord = "";
  for (const match of code.matchAll(TOKEN)) {
    const start = match.index ?? 0;
    if (start > last) out.push(code.slice(last, start));
    const [text, comment, string, number, name] = match;
    const key = out.length;
    if (comment) out.push(span("comment", text, key));
    else if (string) out.push(span("string", text, key));
    else if (number) out.push(span("number", text, key));
    else if (name) {
      const rest = code.slice(start + text.length);
      if (previousWord === "def" || previousWord === "class") out.push(span("definition", text, key));
      else if (KEYWORDS.has(name)) out.push(span("keyword", text, key));
      else if (CONSTANTS.has(name)) out.push(span("constant", text, key));
      else if (BUILTINS.has(name) && /^\s*\(/.test(rest)) out.push(span("builtin", text, key));
      else if (/^\s*\(/.test(rest)) out.push(span("function", text, key));
      else out.push(text);
      previousWord = name;
    }
    if (!name) previousWord = "";
    last = start + text.length;
  }
  if (last < code.length) out.push(code.slice(last));
  return out;
}
