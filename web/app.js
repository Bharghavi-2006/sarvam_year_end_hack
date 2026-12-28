// All document and model text goes through textContent; never innerHTML.
const $ = id => document.getElementById(id);
const LANGS = {"en-IN":"English","hi-IN":"Hindi","bn-IN":"Bengali","gu-IN":"Gujarati","kn-IN":"Kannada","ml-IN":"Malayalam",
  "mr-IN":"Marathi","od-IN":"Odia","pa-IN":"Punjabi","ta-IN":"Tamil","te-IN":"Telugu"};
// English plus the 22 scheduled languages, for questions by voice or text
const VOICE_LANGS = {auto:"Auto-detect", ...LANGS, "as-IN":"Assamese", "brx-IN":"Bodo", "doi-IN":"Dogri", "kok-IN":"Konkani",
  "ks-IN":"Kashmiri", "mai-IN":"Maithili", "mni-IN":"Manipuri", "ne-IN":"Nepali", "sa-IN":"Sanskrit", "sat-IN":"Santali",
  "sd-IN":"Sindhi", "ur-IN":"Urdu"};

let data = null, docId = 0, timer = null, pending = null, recorder = null, opening = false;

async function api(path, body) {
  const r = await fetch(path, body === undefined ? {} : body instanceof FormData ? {method:"POST", body}
    : {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)});
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `Server error ${r.status}`);
  return r.json();
}
const el = (tag, text, attrs = {}) => {
  const e = document.createElement(tag);
  if (text != null) e.textContent = text;
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  return e;
};
const verdictOf = f => f.final_verdict || f.verdict;
const day = s => new Date(s).toLocaleDateString("en-IN", {day:"numeric", month:"short", year:"numeric"});
const unreviewed = () => data.findings.filter(f => !f.decision).length;

function notice(text, label, fn) {
  $("audit").hidden = !text && !data;
  $("message").textContent = text || "";
  $("action").hidden = !label;
  $("action").textContent = label || "";
  $("action").onclick = fn || null;
}

// "hello" (nothing open), "confirm" or "audit"
function stage(name) {
  clearTimeout(timer);
  $("hello").hidden = name !== "hello";
  $("confirm").hidden = name !== "confirm";
  $("send").hidden = name !== "audit";
  $("scopewrap").hidden = name !== "audit";
  if (name === "audit") return;
  data = null; docId = 0;
  $("audit").hidden = $("payment").hidden = $("progress").hidden = true;
  $("clauses").replaceChildren();
  $("answers").replaceChildren();
  $("title").textContent = $("subtitle").textContent = $("sendwhy").textContent = "";
  mark();
}

const mark = () => { for (const b of $("docs").querySelectorAll("button"))
  Number(b.dataset.id) === docId ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"); };

function side(open) {
  document.body.classList.toggle("open", open);
  $("menu").setAttribute("aria-expanded", open);
}

function openDoc(id) {
  side(false);
  stage("audit");
  docId = id; data = null;
  $("clauses").replaceChildren();
  $("answers").replaceChildren();
  $("scope").value = "doc";
  history.replaceState(null, "", `?doc=${id}`);
  mark();
  load();
}

async function listDocs() {
  const docs = await api(`/documents?user=${encodeURIComponent($("user").value)}`);
  $("docs").replaceChildren(...(docs.length ? docs.map(d => {
    const b = el("button", d.name, {type:"button", "data-id":d.id, title:`${d.name} (#${d.id})`});
    b.onclick = () => openDoc(d.id);
    const li = el("li"); li.append(b); return li;
  }) : [el("li", "None yet", {class:"none"})]));
  mark();
  return docs;
}

async function loadDocs() {
  stage("hello");
  try {
    const docs = await listDocs();
    const wanted = Number(new URLSearchParams(location.search).get("doc"));
    if (docs.some(d => d.id === wanted)) openDoc(wanted);
  } catch (e) { $("status").textContent = `Could not list documents. ${e.message}`; }
}

// disables the button and reports progress or failure next to it
async function busy(button, status, text, work) {
  button.disabled = true;
  button.classList.add("loading");
  status.textContent = text;
  status.classList.add("working");
  try { await work(); status.textContent = ""; }
  catch (e) { status.textContent = `That did not work. ${e.message} Try again.`; }
  status.classList.remove("working");
  button.classList.remove("loading");
  button.disabled = false;
}

const toEnd = () => { $("scroll").scrollTop = $("scroll").scrollHeight; };

function attached() {
  const f = $("file").files[0];
  $("attached").hidden = $("langwrap").hidden = !f;
  $("filename").textContent = f?.name || "";
  $("go").textContent = f ? "Check document" : "Send";
}

async function upload() {
  const body = new FormData();
  body.append("user", $("user").value);
  body.append("lang", $("lang").value);
  body.append("file", $("file").files[0]);
  await busy($("go"), $("status"), "Reading the document. This can take a few minutes.", async () => {
    const r = await api("/docs", body);
    pending = {id: r.doc_id, fields: r.fields};
    history.replaceState(null, "", location.pathname);
    stage("confirm");
    for (const input of $("fields").querySelectorAll("[name]")) input.value = r.fields[input.name] ?? "";
    $("file").value = ""; attached();
    $("scroll").scrollTop = 0;
  });
}

async function confirmFields(e) {
  e.preventDefault();
  const fields = {...pending.fields};
  for (const i of $("fields").querySelectorAll("[name]")) fields[i.name] = i.value === "" ? null
    : i.name === "supplier_is_trader" ? i.value === "true" : i.type === "number" ? Number(i.value) : i.value;
  await busy(e.submitter, $("confirmstatus"), "Translating and indexing each clause…", async () => {
    await api(`/docs/${pending.id}/confirm`, {fields});
    await listDocs();
    await api(`/docs/${pending.id}/audit`, {});
    openDoc(pending.id);
  });
}

async function load() {
  clearTimeout(timer);
  const id = docId;
  try {
    const next = await api(`/docs/${id}/audit`);
    if (id !== docId) return;
    data = next;
    render();
    if (data.status === "running") timer = setTimeout(load, 2000);
  } catch (e) { notice(`Could not load the audit. ${e.message}`, "Try again", load); }
}

async function start() {
  try { await api(`/docs/${docId}/audit`, {}); await load(); }
  catch (e) { notice(`Could not start the audit. ${e.message}`, "Try again", start); }
}

function render() {
  const {status, findings, total, error, laws_loaded, payment, doc} = data;
  $("title").textContent = doc.name;
  $("subtitle").textContent = findings.length ? `${findings.length} clauses, ${unreviewed()} unreviewed` : "";
  $("send").disabled = status === "running" || unreviewed() === findings.length;
  $("sendwhy").textContent = !$("send").disabled ? "" : status === "running" ? "Audit still running." : findings.length ? "Review a clause to send." : "Run the audit first.";
  $("payment").hidden = false;
  $("payment").textContent = `Payment deadline check (computed from the confirmed values): ${payment.verdict}. ${payment.why}`;

  $("progress").hidden = status !== "running";
  if (total) { $("progress").max = total; $("progress").value = findings.length; }
  else $("progress").removeAttribute("value");

  if (!laws_loaded) notice("No law is loaded, so nothing can be checked. Load government documents, then run the audit.");
  else if (status === "not_started") notice("This document has not been audited yet. Each clause will be compared with the loaded law.", "Run clause audit", start);
  else if (status === "running") notice(`Comparing with the law: ${findings.length} of ${total || "…"} clauses checked.`);
  else if (status === "failed") notice(`The audit stopped after ${findings.length} of ${total} clauses. ${error || "The server restarted."} Finished findings and your rulings are kept.`, "Resume audit", start);
  else if (!findings.length) notice("No text was read from this document. Upload a clearer copy.");
  else if (findings.some(f => f.english === null)) notice("Translation was unavailable for some clauses. Their original text is shown and they were not checked.", "Retry translation", start);
  else if (!findings.some(f => ["conflicts","penalty"].includes(f.verdict))) notice("No conflict or penalty risk was found against the loaded law. This does not certify the contract as legal.");
  else {
    const count = k => findings.filter(f => verdictOf(f) === k).length;
    notice(`I compared ${findings.length} clauses: ${count("conflicts")} conflict with law, ${count("penalty")} carry penalty risk, ${count("needs_review")} need review. Ask me anything about this document below.`);
  }
  findings.forEach(clause);
}

// Cards are built once and then updated, so polling never closes one or wipes a half-typed note
function clause(f) {
  let li = $(`f${f.id}`);
  if (!li) {
    li = el("li", null, {id:`f${f.id}`});
    const card = el("details"), body = el("div", null, {class:"body"});
    card.open = ["conflicts","penalty"].includes(verdictOf(f));
    card.append(el("summary"), body);
    const note = el("textarea", null, {rows:2});
    note.value = f.note || "";
    const override = el("select");
    const noteLabel = el("label", "Note for the client", {class:"note"}); noteLabel.append(note);
    const overLabel = el("label", "Change verdict "); overLabel.append(override);
    const ruling = el("div", null, {class:"ruling"});
    const accept = el("button", "Accept finding", {type:"button"});
    ruling.append(accept, overLabel, el("span", null, {class:"ruled"}));
    body.append(el("div", null, {class:"text"}), ruling, noteLabel, el("p", null, {class:"saved", role:"status"}));
    const save = async change => {
      const out = li.querySelector(".saved");
      try { await api(`/findings/${f.id}`, change); await load(); out.textContent = "Saved."; }
      catch (e) { out.textContent = `Not saved. ${e.message} Try again.`; }
    };
    accept.onclick = () => save({decision:"accept"});
    override.onchange = () => override.value && save({decision:"override", verdict:override.value});
    note.onchange = () => save({note: note.value});
    li.append(card);
    $("clauses").append(li);
  }
  const key = JSON.stringify([f.verdict, f.final_verdict, f.decision, f.english]);
  if (li.dataset.key === key) return;
  li.dataset.key = key;
  const v = verdictOf(f), lang = data.doc.lang;
  const tag = el("span", null, {class:"v", "data-v":v});
  tag.append(el("i", null, {class:"sw", "data-v":v, "aria-hidden":"true"}), data.verdicts[v] + (f.decision ? ", reviewed" : ""));
  li.querySelector("summary").replaceChildren(el("b", `${f.n}. ${f.english ?? f.original}`), tag);
  const text = li.querySelector(".text");
  text.replaceChildren(el("p", `Original (${VOICE_LANGS[lang] || lang})`, {class:"label"}), el("p", f.original, {lang, dir:"auto"}));
  if (lang !== "en-IN") text.append(el("p", "English translation", {class:"label"}), el("p", f.english ?? "Translation unavailable.", {lang:"en"}));
  text.append(el("p", f.law_title ? `${f.law_title}${f.valid_from ? `, in force from ${day(f.valid_from)}` : ""}` : "No provision cited", {class:"act"}));
  if (f.law_quote) { const q = el("blockquote", null, {lang:"en"}); q.append(el("mark", `“${f.law_quote}”`)); text.append(q); }
  text.append(el("p", f.final_verdict ? `Automatic check said ${data.verdicts[f.verdict].toLowerCase()}: ${f.explanation}` : f.explanation));
  li.querySelector("select").replaceChildren(el("option", "Choose…", {value:""}),
    ...Object.entries(data.verdicts).filter(([k]) => k !== f.verdict).map(([k, name]) => el("option", name, {value:k})));
  li.querySelector("select").value = f.final_verdict || "";
  li.querySelector(".ruling button").disabled = f.decision === "accept";
  li.querySelector(".ruled").textContent = f.decision === "accept" ? "You accepted this finding." : f.decision ? "You changed this verdict." : "Not reviewed yet.";
}

function addAnswer(question, r) {
  $("hello").hidden = true;
  const box = el("div", null, {class:"qa"});
  box.append(el("p", question, {class:"q", dir:"auto"}), el("p", r.answer, {lang:r.lang, dir:"auto"}));
  for (const q of r.quotes) {
    const p = el("p", null, {class:"src", lang:"en"});
    p.append(el("b", q.id.startsWith("doc:") ? "Your document" : q.title), el("br"), el("mark", `“${q.quote}”`));
    box.append(p);
  }
  let player;
  if (r.audio) box.append(player = el("audio", null, {controls:"", src:`data:audio/wav;base64,${r.audio}`}));
  if (r.voice_note) box.append(el("p", r.voice_note, {class:"meta"}));
  box.append(el("p", `${r.checked === false ? "General reply, not checked against law. " : ""}Language: ${VOICE_LANGS[r.lang] || r.lang}`, {class:"meta"}));
  $("answers").append(box);
  toEnd();
  player?.play().catch(() => {});  // autoplay may be blocked; the controls stay
}

const scoped = () => docId && $("scope").value === "doc" ? docId : 0;

async function submit(e) {
  e.preventDefault();
  if ($("go").disabled) return;
  if ($("file").files[0]) return upload();
  const question = $("question").value.trim();
  if (!question) return;
  await busy($("go"), $("status"), "Looking through the sources…", async () => {
    addAnswer(question, await api("/ask", {user:$("user").value, question, lang:$("qlang").value, doc_id:scoped(), voice:true}));
    $("question").value = "";
  });
}

// the speech service wants WAV; browsers record webm, so re-encode as 16 kHz mono
async function toWav(blob) {
  const ctx = new AudioContext({sampleRate:16000});
  const pcm = (await ctx.decodeAudioData(await blob.arrayBuffer())).getChannelData(0);
  ctx.close();
  const view = new DataView(new ArrayBuffer(44 + pcm.length * 2));
  const text = (at, s) => [...s].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
  text(0, "RIFF"); view.setUint32(4, 36 + pcm.length * 2, true); text(8, "WAVEfmt ");
  [[16,4,16],[20,2,1],[22,2,1],[24,4,16000],[28,4,32000],[32,2,2],[34,2,16]]
    .forEach(([at, size, v]) => view[size === 4 ? "setUint32" : "setUint16"](at, v, true));
  text(36, "data"); view.setUint32(40, pcm.length * 2, true);
  pcm.forEach((v, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, v)) * 0x7fff, true));
  return new Blob([view], {type:"audio/wav"});
}

// the ring around the mic grows with what the microphone hears; returns a function that stops it
function meter(stream) {
  const ctx = new AudioContext(), analyser = ctx.createAnalyser();
  ctx.createMediaStreamSource(stream).connect(analyser);
  const wave = new Float32Array(analyser.fftSize);
  let frame;
  (function draw() {
    analyser.getFloatTimeDomainData(wave);
    const rms = Math.sqrt(wave.reduce((sum, v) => sum + v * v, 0) / wave.length);
    $("mic").style.setProperty("--level", Math.min(1, rms * 8).toFixed(2));
    frame = requestAnimationFrame(draw);
  })();
  return () => { cancelAnimationFrame(frame); ctx.close(); };
}

function recording(on) {
  const label = on ? "Stop and send" : "Speak your question";
  $("mic").classList.toggle("recording", on);
  $("mic").setAttribute("aria-label", label);
  $("mic").title = label;
}

async function mic() {
  if (recorder) return recorder.stop();
  if (opening) return;  // a second click while the browser asks for permission must not start a second recorder
  opening = true;
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({audio:true}); }
  catch { return $("status").textContent = "Microphone is not available. Allow access in the browser, or type the question."; }
  finally { opening = false; }
  const chunks = [], rec = recorder = new MediaRecorder(stream);
  const limit = setTimeout(() => rec.state === "recording" && rec.stop(), 29000);
  rec.ondataavailable = e => chunks.push(e.data);
  let stopMeter;
  rec.onstop = async () => {
    clearTimeout(limit);
    stopMeter?.();
    stream.getTracks().forEach(t => t.stop());
    recorder = null;
    recording(false);
    await busy($("mic"), $("status"), "Listening to your question…", async () => {
      const body = new FormData();
      body.append("user", $("user").value);
      body.append("doc_id", scoped());
      body.append("lang", $("qlang").value);
      body.append("file", await toWav(new Blob(chunks)), "q.wav");
      const r = await api("/ask/voice", body);
      addAnswer(r.heard, r);
    });
  };
  rec.start();
  stopMeter = meter(stream);
  recording(true);
  $("status").textContent = "Listening, up to 29 seconds. Click the mic to send.";
}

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
        a.append(el("p", i.law_title, {class:"meta", lang:"en"}), q);
        if (i.valid_from) a.append(el("p", `${r.in_force} ${day(i.valid_from)}`, {class:"meta"}));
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

$("user").onchange = () => { history.replaceState(null, "", location.pathname); loadDocs(); };
$("new").onclick = () => { history.replaceState(null, "", location.pathname); side(false); stage("hello"); $("file").click(); };
$("menu").onclick = () => side(!document.body.classList.contains("open"));
$("send").onclick = send;
for (const id of ["lang", "qlang"]) {
  $(id).replaceChildren(...Object.entries(VOICE_LANGS).map(([k, v]) => el("option", v, {value:k})));
  $(id).value = "auto";
}
$("fields").onsubmit = confirmFields;
$("composer").onsubmit = submit;
$("question").onkeydown = e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("composer").requestSubmit(); } };
$("file").onchange = attached;
$("unattach").onclick = () => { $("file").value = ""; attached(); };
$("box").ondragover = e => e.preventDefault();
$("box").ondrop = e => { e.preventDefault(); $("file").files = e.dataTransfer.files; attached(); };
$("mic").onclick = mic;
loadDocs();
