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
- Login / create account screen first. Left sidebar: new chat, new document, chats, checked documents, account. Behind "Menu" below 760px.
- Dark only. The printed client report stays light.
- One centred column (760px): greeting, confirm card, clause cards, questions and answers.
- Composer pinned at the bottom: a pill with attach, question, mic (dictation, answered in text) and voice
  conversation. Send replaces voice once something is typed or attached. Languages and scope sit below.
- Voice conversation: orb above the pill, "Type" field, mute and close. Only this mode answers aloud.

## Rules
- Clay marks the one main action. Serif is for headings, answers and law quotes; sans for controls.
- Every verdict has its word and its swatch line style, never colour alone.
- Law quotes are verbatim, highlighted, with title and in-force date.
- "Not covered" is never shown as legal or consistent.
