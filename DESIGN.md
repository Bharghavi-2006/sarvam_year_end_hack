---
name: NyaAI
description: A quiet dark chat workspace where a document is checked against law, then questioned.
colors:
  page: "#262624"
  sidebar: "#1f1e1d"
  card: "#30302e"
  ink: "#f0eee6"
  soft-ink: "#b4b1a7"
  rule-line: "#45443f"
  clay: "#b45535"
  accent-text: "#e58e6c"
  clay-deep: "#9c472b"
  quote-wash: "#57481d"
  conflict: "#f0938d"
typography:
  heading:
    fontFamily: "'Source Serif 4', 'Noto Serif Devanagari', Georgia, serif"
  body:
    fontFamily: "ui-sans-serif, system-ui, 'Segoe UI', 'Nirmala UI', sans-serif"
    fontSize: "15px"
---

# Design system: NyaAI

Replaces the earlier maroon "annotated law book". The user asked for a layout like claude.ai.

## Layout
Two pages. Login / create account first on both.
- `index.html`, Documents: annotated-law-book layout in the same dark colours and fonts as chat. Left: upload and
  files with status. Then numbered clause cells with a filtering legend, clause list, clause detail. Small chat
  widget about the open document, bottom right. With no document: only the upload prompt.
- `chat.html`, general chat about rules: the dark claude.ai-like layout (colours above), text and voice, no documents.

## Rules
- In chat, clay marks the one main action. Serif is for headings, answers and law quotes; sans for controls.
- Every verdict has its word and its swatch line style, never colour alone.
- Law quotes are verbatim, highlighted, with title and in-force date.
- "Not covered" is never shown as legal or consistent.
