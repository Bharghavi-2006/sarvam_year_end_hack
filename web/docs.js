// Documents: upload, per-clause verdicts, and a small chat about the open document. general chat is chat.html.
let data = null, docId = 0, selected = 0, filter = null, timer = null, chat = null;
const verdictOf = f => f.final_verdict || f.verdict;
const unreviewed = () => data.findings.filter(f => !f.decision).length;
const swatch = v => el("i", null, {class:"sw", "data-v":v, "aria-hidden":"true"});
const tag = (v, text) => { const t = el("span", null, {class:"v", "data-v":v}); t.append(swatch(v), text); return t; };
const press = (label, attrs, fn) => { const b = el("button", label, {type:"button", ...attrs}); b.onclick = fn; return b; };

// the worst finding names the document; "not covered" is never counted as passing
function standing(d) {
  const c = d.counts, n = (k, one, many) => `${c[k]} ${c[k] === 1 ? one : many}`;
  if (d.status === "running") return ["not_covered", `Checking ${d.checked} of ${d.total || "…"}`];
  if (d.status === "not_started") return ["not_covered", "Not checked yet"];
  if (d.status === "failed") return ["needs_review", `Stopped at ${d.checked} of ${d.total}`];
  if (!d.total) return ["needs_review", "No text was read"];
  if (c.conflicts) return ["conflicts", n("conflicts", "conflict", "conflicts")];
  if (c.penalty) return ["penalty", n("penalty", "penalty risk", "penalty risks")];
  if (c.needs_review) return ["needs_review", n("needs_review", "needs review", "need review")];
  return c.consistent ? ["consistent", "No conflict found"] : ["not_covered", "Not covered by loaded law"];
}

async function listDocs() {
  const docs = await api("/documents");
  $("docs").replaceChildren(...(docs.length ? docs.map(d => {
    const li = el("li"), b = press(null, {title:d.name, ...(d.id === docId ? {"aria-current":"page"} : {})}, () => openDoc(d.id));
    b.append(el("b", d.name), tag(...standing(d)));
    li.append(b, press("Delete", {class:"delete", "aria-label":`Delete ${d.name}`, ...(d.status === "running" ? {disabled:""} : {})}, () => remove(d)));
    return li;
  }) : [el("li", "None yet", {class:"small"})]));
  $("empty").hidden = !!docId || docs.length > 0;
  return docs;
}

async function remove(d) {
  if (!confirm(`Delete ${d.name}? Its findings, your notes and its chat are removed for good.`)) return;
  try {
    const r = await fetch(`/docs/${d.id}`, {method:"DELETE"});
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `Server error ${r.status}`);
    const open = d.id === docId;
    if (open) { close(); history.replaceState(null, "", location.pathname); }
    const left = await listDocs();
    if (open && left.length) await openDoc(left[0].id);
    $("upstatus").textContent = "";
  } catch (e) { $("upstatus").textContent = `Not deleted. ${e.message}`; }
}

function close() {
  clearTimeout(timer);
  docId = 0; data = null; chat = null;
  $("doc").hidden = $("askopen").hidden = $("widget").hidden = true;
}

async function openDoc(id) {
  close();
  docId = id; selected = 0; filter = null;
  $("empty").hidden = true;
  $("doc").hidden = $("askopen").hidden = false;
  $("askopen").setAttribute("aria-expanded", "false");
  for (const x of ["title", "subtitle", "message", "payment", "status"]) $(x).textContent = "";
  for (const x of ["cells", "legend", "clauses", "detail", "answers"]) $(x).replaceChildren();
  delete $("detail").dataset.key;
  history.replaceState(null, "", `?doc=${id}`);
  await Promise.all([load(), listDocs(), history_(id)]);
}

function notice(text, label, fn) {
  $("message").textContent = text;
  $("action").hidden = !label;
  $("action").textContent = label || "";
  $("action").onclick = fn || null;
}

async function load() {
  clearTimeout(timer);
  const id = docId;
  try {
    const next = await api(`/docs/${id}/audit`);
    if (id !== docId) return;
    data = next;
    render();
    if (data.status === "running") timer = setTimeout(() => { load(); listDocs().catch(() => {}); }, 2000);
  } catch (e) { if (id === docId) notice(`Could not load this document. ${e.message}`, "Try again", load); }
}

async function start() {
  try { await api(`/docs/${docId}/audit`, {}); await load(); await listDocs(); }
  catch (e) { notice(`Could not start the check. ${e.message}`, "Try again", start); }
}

function render() {
  const {status, findings, total, error, laws_loaded, payment, doc, verdicts} = data;
  const count = k => findings.filter(f => verdictOf(f) === k).length;
  $("title").textContent = doc.name;
  $("subtitle").textContent = `${findings.length} clauses · ${unreviewed()} unreviewed · Legal information, not legal advice.`;
  $("send").disabled = status === "running" || unreviewed() === findings.length;
  $("sendwhy").textContent = !$("send").disabled ? "" : status === "running" ? "Check still running." : findings.length ? "Review a clause to send." : "Run the check first.";
  $("payment").textContent = payment ? `Payment deadline check (values read automatically, not confirmed): ${payment.verdict}. ${payment.why}`
    : "Checked only against the law loaded here, so a clause marked \"Not covered\" may still be unlawful.";
  $("progress").hidden = status !== "running";
  if (total) { $("progress").max = total; $("progress").value = findings.length; } else $("progress").removeAttribute("value");

  if (!laws_loaded) notice("No law is loaded, so nothing can be checked.");
  else if (status === "not_started") notice("This document has not been checked yet.", "Check clauses", start);
  else if (status === "running") notice(`Going through the clauses: ${findings.length} of ${total || "…"} checked.`);
  else if (status === "failed") notice(`The check stopped after ${findings.length} of ${total} clauses. ${error || "The server restarted."}`, "Resume check", start);
  else if (!findings.length) notice("No clause was read from this document. Upload a clearer copy.");
  else if (findings.some(f => f.english === null)) notice("Some clauses could not be translated and were not checked.", "Retry translation", start);
  else notice(`${count("conflicts")} break the law, ${count("penalty")} could lead to a violation, ${count("consistent")} follow it, ${count("needs_review")} need review, ${count("not_covered")} not covered.`);

  if (!findings.some(f => f.id === selected))
    selected = (findings.find(f => ["conflicts","penalty"].includes(verdictOf(f))) || findings[0])?.id || 0;
  const shown = findings.filter(f => !filter || verdictOf(f) === filter);
  const label = f => `Clause ${f.n}: ${verdicts[verdictOf(f)]}`;
  const attrs = f => ({"data-v":verdictOf(f), ...(f.id === selected ? {"aria-current":"true"} : {}), ...(f.decision ? {"data-reviewed":""} : {})});
  // rebuilt each poll; the scroll position of the list survives because the list element itself stays
  $("cells").replaceChildren(...findings.map(f => press(f.n, {class:"cell", "aria-label":label(f), ...attrs(f)}, () => pick(f.id))));
  $("legend").replaceChildren(...Object.entries(verdicts).map(([k, name]) => {
    const b = press(null, {"aria-pressed":filter === k}, () => { filter = filter === k ? null : k;
      if (filter && verdictOf(findings.find(f => f.id === selected) || {}) !== filter) selected = findings.find(f => verdictOf(f) === filter)?.id || selected;
      render(); });
    b.append(swatch(k), `${name} (${count(k)})`); return b;
  }));
  $("clauses").replaceChildren(...shown.map(f => {
    const li = el("li"), b = press(null, {class:"row", ...attrs(f)}, () => pick(f.id));
    b.append(el("b", `${f.n}. ${f.english ?? f.original}`), tag(verdictOf(f), verdicts[verdictOf(f)] + (f.decision ? ", reviewed" : "")));
    li.append(b); return li;
  }));
  detail();
}

function pick(id) { selected = id; render(); }

// built again only when the clause or its ruling changes, so polling never wipes a half-typed note
function detail() {
  const f = data.findings.find(x => x.id === selected), box = $("detail");
  if (!f) { box.replaceChildren(); delete box.dataset.key; return; }
  const key = JSON.stringify([f.id, f.verdict, f.final_verdict, f.decision, f.english]);
  if (box.dataset.key === key) return;
  box.dataset.key = key;
  const v = verdictOf(f), lang = data.doc.lang, names = data.verdicts;
  const side = (label, text, attrs) => { const d = el("div"); d.append(el("p", label, {class:"label"}), el("p", text, {class:"clause", ...attrs})); return d; };
  const texts = el("div", null, {class:"texts"});
  texts.append(side(`Original (${VOICE_LANGS[lang] || lang})`, f.original, {lang, dir:"auto"}));
  if (lang !== "en-IN") texts.append(side("English translation", f.english ?? "Translation unavailable.", {lang:"en"}));
  const law = el("div", null, {class:"prov"});
  law.append(el("p", f.law_title ? `${f.law_title}${f.valid_from ? `, in force from ${day(f.valid_from)}` : ""}` : "No provision cited", {class:"act"}));
  if (f.law_quote) { const q = el("blockquote", null, {lang:"en"}); q.append(el("mark", `“${f.law_quote}”`)); law.append(q); }
  law.append(el("p", f.final_verdict ? `Automatic check said ${names[f.verdict].toLowerCase()}: ${f.explanation}` : f.explanation));

  const saved = el("p", null, {class:"label", role:"status"});
  const save = async change => {
    try { await api(`/findings/${f.id}`, change); await load(); await listDocs(); }
    catch (e) { saved.textContent = `Not saved. ${e.message} Try again.`; }
  };
  const accept = press("Accept finding", {class:"accept"}, () => save({decision:"accept"}));
  accept.disabled = f.decision === "accept";
  const override = el("select");
  override.append(el("option", "Choose…", {value:""}), ...Object.entries(names).filter(([k]) => k !== f.verdict).map(([k, n]) => el("option", n, {value:k})));
  override.value = f.final_verdict || "";
  override.onchange = () => override.value && save({decision:"override", verdict:override.value});
  const overLabel = el("label", "Change verdict "); overLabel.append(override);
  const ruling = el("div", null, {class:"ruling"});
  ruling.append(accept, overLabel, el("span", f.decision === "accept" ? "You accepted this finding." : f.decision ? "You changed this verdict." : "Not reviewed yet.", {class:"label"}));
  const note = el("textarea", null, {rows:3});
  note.value = f.note || "";
  note.onchange = () => { f.note = note.value; save({note:note.value}); };
  const noteLabel = el("label", "Note for the client", {class:"note"}); noteLabel.append(note);
  box.replaceChildren(el("h2", `Clause ${f.n}: ${names[v]}`), texts, law, ruling, noteLabel, saved);
}

// one file at a time; a file that fails is reported and the rest still go through
async function addFiles(files) {
  const list = [...files], failed = [];
  $("file").disabled = $("file2").disabled = true;
  for (const [i, file] of list.entries()) {
    $("upstatus").textContent = `Reading ${file.name} (${i + 1} of ${list.length}). This can take a few minutes.`;
    try {
      const body = new FormData();
      body.append("lang", $("lang").value);
      body.append("file", file);
      const r = await api("/docs", body);
      await api(`/docs/${r.doc_id}/audit`, {});
      await openDoc(r.doc_id);
    } catch (e) { failed.push(`${file.name}: ${e.message}`); }
  }
  $("upstatus").textContent = failed.length ? `Not uploaded. ${failed.join("; ")}` : "";
  $("file").value = $("file2").value = "";
  $("file").disabled = $("file2").disabled = false;
}

function addAnswer(question, r) {
  $("answers").append(answerBox(question, r));
  $("answers").scrollTop = $("answers").scrollHeight;
}

// the widget continues this document's last chat
async function history_(id) {
  try {
    const old = (await api("/chats")).find(c => c.doc_id === id);
    if (!old || id !== docId) return;
    const turns = await api(`/chats/${old.chat}`);
    if (id !== docId) return;
    chat = old.chat;
    for (const t of turns) addAnswer(t.question, t);
  } catch (e) { $("status").textContent = `Could not load earlier questions. ${e.message}`; }
}

async function ask(e) {
  e.preventDefault();
  const question = $("question").value.trim(), id = docId;
  if (!question || $("go").disabled) return;
  $("go").disabled = true;
  $("status").textContent = "Looking through the sources…";
  try {
    const r = await api("/ask", {question, chat, lang:"auto", doc_id:id});
    if (id === docId) { chat = r.chat; addAnswer(question, r); $("question").value = ""; $("status").textContent = ""; }
  } catch (err) { $("status").textContent = `That did not work. ${err.message} Try again.`; }
  $("go").disabled = false;
}

const widget = open => {
  $("widget").hidden = !open;
  $("askopen").hidden = open;
  $("askopen").setAttribute("aria-expanded", open);
  if (open) $("question").focus();
};

async function send() {
  const left = unreviewed();
  if (left && !confirm(`${left} clauses are unreviewed and will be left out of the report. Continue?`)) return;
  $("send").disabled = true;
  $("send").textContent = "Preparing report…";
  try {
    const r = await api(`/docs/${data.doc.id}/report`);
    const rep = $("report");
    rep.lang = r.lang;
    rep.replaceChildren(el("h1", r.name), el("p", r.disclaimer),
      ...(r.left_out ? [el("p", r.left_out)] : []),
      ...(r.untranslated ? [el("p", "Some text could not be translated and is shown in English.", {lang:"en"})] : []),
      ...r.items.map(i => {
        const a = el("article");
        a.append(el("h2", `${i.n}. ${i.verdict}`), el("p", i.clause));
        if (i.explanation) a.append(el("p", i.explanation));
        if (i.law_quote) {
          const q = el("p"); q.append(el("mark", `“${i.law_quote}”`, {lang:"en"}));
          a.append(el("p", i.law_title, {lang:"en"}), q);
          if (i.valid_from) a.append(el("p", `${r.in_force} ${day(i.valid_from)}`));
          if (i.law_quote_translated) a.append(el("p", i.law_quote_translated));
        }
        if (i.note) a.append(el("p", i.note));
        return a;
      }));
    await document.fonts.ready;
    if (r.untranslated && !confirm("Translation was unavailable for part of this report. Print it with English text? Cancel to retry later.")) throw null;
    window.print();
  } catch (e) { if (e) alert(`Could not prepare the report. ${e.message}`); }
  $("send").textContent = "Send to client";
  $("send").disabled = false;
}

async function boot() {
  close();
  try {
    await whoAmI();
    const q = new URLSearchParams(location.search), docs = await listDocs();
    const doc = docs.find(d => d.id === Number(q.get("doc"))) || docs[0];
    if (doc) await openDoc(doc.id);
  } catch (e) { if ($("auth").hidden) $("upstatus").textContent = `Could not load your documents. ${e.message}`; }
}

$("lang").replaceChildren(...Object.entries(VOICE_LANGS).map(([k, v]) => el("option", v, {value:k})));
for (const id of ["file", "file2"]) $(id).onchange = () => addFiles($(id).files);
document.ondragover = e => e.preventDefault();
document.ondrop = e => { e.preventDefault(); if (!$("file").disabled && e.dataTransfer.files.length) addFiles(e.dataTransfer.files); };
$("askopen").onclick = () => widget(true);
$("askclose").onclick = () => { widget(false); $("askopen").focus(); };
$("askform").onsubmit = ask;
$("question").onkeydown = e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("askform").requestSubmit(); } };
$("send").onclick = send;
onLogin = boot;
onLogout = close;
// old chat links pointed here
if (new URLSearchParams(location.search).has("chat")) location.replace(`chat.html${location.search}`); else boot();
