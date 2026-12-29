// All document and model text goes through textContent; never innerHTML.
const $ = id => document.getElementById(id);
const LANGS = {"en-IN":"English","hi-IN":"Hindi","bn-IN":"Bengali","gu-IN":"Gujarati","kn-IN":"Kannada","ml-IN":"Malayalam",
  "mr-IN":"Marathi","od-IN":"Odia","pa-IN":"Punjabi","ta-IN":"Tamil","te-IN":"Telugu"};
// English plus the 22 scheduled languages, for questions by voice or text
const VOICE_LANGS = {auto:"Auto-detect", ...LANGS, "as-IN":"Assamese", "brx-IN":"Bodo", "doi-IN":"Dogri", "kok-IN":"Konkani",
  "ks-IN":"Kashmiri", "mai-IN":"Maithili", "mni-IN":"Manipuri", "ne-IN":"Nepali", "sa-IN":"Sanskrit", "sat-IN":"Santali",
  "sd-IN":"Sindhi", "ur-IN":"Urdu"};

let data = null, docId = 0, timer = null, recorder = null, opening = false, live = null;  // live: voice conversation
let chat = null, view = 0, registering = false;  // view changes whenever another chat or document is shown

async function api(path, body) {
  const r = await fetch(path, body === undefined ? {} : body instanceof FormData ? {method:"POST", body}
    : {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)});
  if (r.status === 401 && path !== "/login") showAuth();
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

// "hello" (nothing open) or "audit"
function stage(name) {
  clearTimeout(timer);
  endVoice();
  view++; chat = null;
  $("answers").replaceChildren();
  $("hello").hidden = name !== "hello";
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

const link = (label, id, key, open) => {
  const b = el("button", label, {type:"button", [`data-${key}`]:id, title:label});
  b.onclick = open;
  const li = el("li"); li.append(b); return li;
};
const none = () => el("li", "None yet", {class:"none"});

async function listChats() {
  const chats = await api("/chats");
  $("chats").replaceChildren(...(chats.length ? chats.map(c => link(c.title, c.chat, "chat", () => openChat(c))) : [none()]));
  markChat();
  return chats;
}

const markChat = () => { for (const b of $("chats").querySelectorAll("button"))
  b.dataset.chat === chat ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"); };

async function openChat(c) {
  side(false);
  if (c.doc_id) openDoc(c.doc_id); else { history.replaceState(null, "", location.pathname); stage("hello"); }
  chat = c.chat;
  markChat();
  const at = view;
  try {
    const turns = await api(`/chats/${c.chat}`);
    if (at !== view) return;
    for (const t of turns) addAnswer(t.question, t);
    history.replaceState(null, "", `?chat=${c.chat}`);
  } catch (e) { $("status").textContent = `Could not open that chat. ${e.message}`; }
}

async function listDocs() {
  const docs = await api("/documents");
  $("docs").replaceChildren(...(docs.length ? docs.map(d => link(d.name, d.id, "id", () => openDoc(d.id))) : [none()]));
  mark();
  return docs;
}

async function boot() {
  stage("hello");
  try {
    $("who").textContent = (await api("/me")).user;
    $("auth").hidden = true;
    const [docs, chats] = await Promise.all([listDocs(), listChats()]);
    const q = new URLSearchParams(location.search);
    const doc = docs.find(d => d.id === Number(q.get("doc"))), old = chats.find(c => c.chat === q.get("chat"));
    if (old) openChat(old); else if (doc) openDoc(doc.id);
  } catch (e) { if ($("auth").hidden) $("status").textContent = `Could not load your account. ${e.message}`; }
}

function showAuth() {
  endVoice();
  $("auth").hidden = false;
  $("username").focus();
}

function switchAuth() {
  registering = !registering;
  $("authtitle").textContent = registering ? "Create your NyaAI account" : "Log in to NyaAI";
  $("authgo").textContent = registering ? "Create account" : "Log in";
  $("authswitch").textContent = registering ? "I already have an account" : "Create account";
  $("password").autocomplete = registering ? "new-password" : "current-password";
  $("password").minLength = registering ? 8 : 0;
  $("autherror").textContent = "";
}

async function authenticate(e) {
  e.preventDefault();
  $("authgo").disabled = true;
  try {
    await api(registering ? "/register" : "/login", {username:$("username").value, password:$("password").value});
    $("password").value = "";
    history.replaceState(null, "", location.pathname);
    await boot();
  } catch (err) { $("autherror").textContent = err.message; }
  $("authgo").disabled = false;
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
  $("go").title = f ? "Check document" : "Send";
  $("go").setAttribute("aria-label", $("go").title);
  sync();
}

// nothing typed or attached: offer voice; otherwise offer send. A voice conversation has its own buttons.
function sync() {
  const input = !!($("question").value.trim() || $("file").files[0]), on = !!live;
  $("go").hidden = on || !input;
  $("talk").hidden = on || input;
  $("mic").hidden = on;
  $("mute").hidden = $("end").hidden = $("orb").hidden = !on;
  $("question").placeholder = on ? "Type" : "Ask NyaAI";
}

async function upload() {
  const body = new FormData();
  body.append("lang", $("lang").value);
  body.append("file", $("file").files[0]);
  await busy($("go"), $("status"), "Reading and checking the document. This can take a few minutes.", async () => {
    const r = await api("/docs", body);
    $("file").value = ""; attached();
    await listDocs();
    await api(`/docs/${r.doc_id}/audit`, {});
    openDoc(r.doc_id);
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
  const {status, findings, total, error, laws_loaded, payment, doc, kind} = data;
  $("title").textContent = doc.name;
  $("subtitle").textContent = findings.length ? `${findings.length} clauses, ${unreviewed()} unreviewed` : "";
  $("send").disabled = status === "running" || unreviewed() === findings.length;
  $("sendwhy").textContent = !$("send").disabled ? "" : status === "running" ? "Audit still running." : findings.length ? "Review a clause to send." : "Run the audit first.";
  $("payment").hidden = false;
  $("payment").textContent = payment
    ? `Payment deadline check (computed from values read automatically, not confirmed): ${payment.verdict}. ${payment.why}`
    : `${kind === "employment" ? "This looks like an employment document. " : ""}It was checked against the BNS and BNSS only. Labour, wage, maternity and workplace harassment laws are not loaded, so a clause marked "Not covered" may still be unlawful.`;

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
  if (r.stale) return;  // the user moved to another chat while waiting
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
  return player;
}

const scoped = () => docId && $("scope").value === "doc" ? docId : 0;

// the server says which chat the turn was stored in
async function turn(send) {
  const at = view, r = await send();
  if (at === view) { chat = r.chat; history.replaceState(null, "", `?chat=${chat}`); }
  else r.stale = true;
  listChats().catch(() => {});
  return r;
}

const askText = (question, voice) => turn(() => api("/ask", {question, chat, lang:$("qlang").value, doc_id:scoped(), voice}));

async function askSpoken(chunks, voice) {
  const body = new FormData();
  if (chat) body.append("chat", chat);
  body.append("doc_id", scoped());
  body.append("lang", $("qlang").value);
  body.append("voice", voice);
  body.append("file", await toWav(new Blob(chunks)), "q.wav");
  return turn(() => api("/ask/voice", body));
}

// typed questions get text back; only a voice conversation is answered aloud
async function submit(e) {
  e.preventDefault();
  if ($("go").disabled) return;
  if ($("file").files[0]) { endVoice(); return upload(); }
  const question = $("question").value.trim();
  if (!question) return;
  if (live) {
    if (live.busy) return;
    $("question").value = "";
    discard(live);
    return answer(live, async () => ({...await askText(question, true), heard:question}));
  }
  await busy($("go"), $("status"), "Looking through the sources…", async () => {
    addAnswer(question, await askText(question, false));
    $("question").value = "";
  });
  sync();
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

// the ring around `target` grows with what the microphone hears; returns a function that stops it
function meter(stream, target, heard) {
  const ctx = new AudioContext(), analyser = ctx.createAnalyser();
  ctx.createMediaStreamSource(stream).connect(analyser);
  const wave = new Float32Array(analyser.fftSize);
  let frame;
  (function draw() {
    analyser.getFloatTimeDomainData(wave);
    const rms = Math.sqrt(wave.reduce((sum, v) => sum + v * v, 0) / wave.length);
    target.style.setProperty("--level", Math.min(1, rms * 8).toFixed(2));
    frame = requestAnimationFrame(draw);
    heard?.(rms);
  })();
  return () => { cancelAnimationFrame(frame); ctx.close(); target.style.removeProperty("--level"); };
}

function recording(on) {
  const label = on ? "Stop and send" : "Speak your question";
  $("mic").classList.toggle("recording", on);
  $("mic").setAttribute("aria-label", label);
  $("mic").title = label;
  $("talk").disabled = on;
}

async function microphone() {
  if (opening) return null;  // a second click while the browser asks for permission must not start a second recorder
  opening = true;
  try { return await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true, noiseSuppression:true}}); }
  catch { $("status").textContent = "Microphone is not available. Allow access in the browser, or type the question."; return null; }
  finally { opening = false; }
}

// dictation: speak the question, read the answer
async function mic() {
  if (recorder) return recorder.stop();
  const stream = await microphone();
  if (!stream) return;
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
      const r = await askSpoken(chunks, false);
      addAnswer(r.heard, r);
    });
  };
  rec.start();
  stopMeter = meter(stream, $("mic"));
  recording(true);
  $("status").textContent = "Listening, up to 29 seconds. Click the mic to send.";
}

// voice conversation: listen, stop at a pause, answer aloud, listen again
function orb(state, text) {
  $("orb").dataset.state = state;
  $("status").textContent = text;
}

async function startVoice() {
  if (live || recorder) return;
  const stream = await microphone();
  if (!stream) return;
  live = {stream, silent:0};
  $("mute").setAttribute("aria-pressed", "false");
  $("hello").hidden = true;
  sync();
  listen(live);
}

function listen(s) {
  if (live !== s) return;
  s.busy = false;
  const chunks = [], rec = s.rec = new MediaRecorder(s.stream);
  let spoke = false, quietSince = 0;
  rec.ondataavailable = e => chunks.push(e.data);
  const stop = () => rec.state === "recording" && rec.stop();
  const limit = setTimeout(stop, 29000);
  // shortcut: fixed loudness threshold; use a real voice detector if noisy rooms matter
  const stopMeter = meter(s.stream, $("orb"), rms => {
    if (rms > 0.02) { spoke = true; quietSince = 0; }
    else if (spoke && performance.now() - (quietSince ||= performance.now()) > 1400) stop();  // 1.4s pause ends the turn
  });
  s.skip = () => { spoke = true; stop(); };
  rec.onstop = () => {
    clearTimeout(limit);
    stopMeter();
    if (live !== s || s.rec !== rec) return;  // thrown away
    if (!spoke) return listen(s);  // silence is never sent
    answer(s, () => askSpoken(chunks, true));
  };
  rec.start();
  orb("listening", "Listening. Pause to send.");
}

function discard(s) {
  const rec = s.rec;
  s.rec = null;
  if (rec?.state === "recording") rec.stop();
  s.player?.pause();
  s.done?.();
}

async function answer(s, get) {
  s.busy = true;
  s.skip = null;
  orb("thinking", "Looking through the sources…");
  try {
    const r = await get();
    if (live !== s) return;
    s.silent = 0;
    const player = s.player = addAnswer(r.heard, r);
    if (player) {
      orb("speaking", "Speaking. Tap the circle to interrupt.");
      await new Promise(done => {
        s.done = done;
        s.skip = () => { player.pause(); done(); };
        player.onended = player.onerror = done;
        player.play().catch(done);
      });
    }
    listen(s);
  } catch (e) {
    if (live !== s) return;
    if (/No speech/.test(e.message) && ++s.silent < 3) return listen(s);
    endVoice();
    $("status").textContent = `Voice conversation stopped. ${e.message}`;
  }
}

function endVoice() {
  const s = live;
  if (!s) return;
  live = null;
  discard(s);
  s.stream.getTracks().forEach(t => t.stop());
  $("status").textContent = "";
  sync();
}

function mute() {
  const on = $("mute").getAttribute("aria-pressed") !== "true";
  $("mute").setAttribute("aria-pressed", on);
  live?.stream.getTracks().forEach(t => t.enabled = !on);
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

$("authform").onsubmit = authenticate;
$("authswitch").onclick = switchAuth;
$("logout").onclick = async () => { await api("/logout", {}); location.href = location.pathname; };  // reload clears everything shown
$("newchat").onclick = () => { history.replaceState(null, "", location.pathname); side(false); stage("hello"); markChat(); $("question").focus(); };
$("new").onclick = () => { history.replaceState(null, "", location.pathname); side(false); stage("hello"); $("file").click(); };
$("menu").onclick = () => side(!document.body.classList.contains("open"));
$("send").onclick = send;
for (const id of ["lang", "qlang"]) {
  $(id).replaceChildren(...Object.entries(VOICE_LANGS).map(([k, v]) => el("option", v, {value:k})));
  $(id).value = "auto";
}
$("composer").onsubmit = submit;
$("question").onkeydown = e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("composer").requestSubmit(); } };
$("file").onchange = attached;
$("unattach").onclick = () => { $("file").value = ""; attached(); };
$("box").ondragover = e => e.preventDefault();
$("box").ondrop = e => { e.preventDefault(); $("file").files = e.dataTransfer.files; attached(); };
$("mic").onclick = mic;
$("talk").onclick = startVoice;
$("end").onclick = endVoice;
$("mute").onclick = mute;
$("orb").onclick = () => live?.skip?.();
$("question").oninput = sync;
boot();
