// The general chatbot: rules and law, by text or voice. Documents live on index.html.
let timer = null, recorder = null, opening = false, live = null;  // live: voice conversation
let chat = null, view = 0;  // view changes whenever another chat is shown

function stage() {
  endVoice();
  view++; chat = null;
  $("answers").replaceChildren();
  $("hello").hidden = false;
}

function side(open) {
  document.body.classList.toggle("open", open);
  $("menu").setAttribute("aria-expanded", open);
}

const link = (label, id, key, open) => {
  const b = el("button", label, {type:"button", [`data-${key}`]:id, title:label});
  b.onclick = open;
  const li = el("li"); li.append(b); return li;
};
const none = () => el("li", "None yet", {class:"none"});

async function listChats() {
  const chats = (await api("/chats")).filter(c => !c.doc_id);  // document chats stay with their document
  $("chats").replaceChildren(...(chats.length ? chats.map(c => link(c.title, c.chat, "chat", () => openChat(c))) : [none()]));
  markChat();
  return chats;
}

const markChat = () => { for (const b of $("chats").querySelectorAll("button"))
  b.dataset.chat === chat ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"); };

async function openChat(c) {
  side(false);
  stage();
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

async function boot() {
  stage();
  try {
    await whoAmI();
    const chats = await listChats(), old = chats.find(c => c.chat === new URLSearchParams(location.search).get("chat"));
    if (old) openChat(old);
  } catch (e) { if ($("auth").hidden) $("status").textContent = `Could not load your account. ${e.message}`; }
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

// nothing typed: offer voice; otherwise offer send. A voice conversation has its own buttons.
function sync() {
  const input = !!$("question").value.trim(), on = !!live;
  $("go").hidden = on || !input;
  $("talk").hidden = on || input;
  $("mic").hidden = on;
  $("mute").hidden = $("end").hidden = $("orb").hidden = !on;
  $("question").placeholder = on ? "Type" : "Ask NyaAI";
}

function addAnswer(question, r) {
  if (r.stale) return;  // the user moved to another chat while waiting
  $("hello").hidden = true;
  const box = answerBox(question, r);
  $("answers").append(box);
  toEnd();
  return box.querySelector("audio");
}

// the server says which chat the turn was stored in
async function turn(send) {
  const at = view, r = await send();
  if (at === view) { chat = r.chat; history.replaceState(null, "", `?chat=${chat}`); }
  else r.stale = true;
  listChats().catch(() => {});
  return r;
}

const askText = (question, voice) => turn(() => api("/ask", {question, chat, lang:$("qlang").value, voice}));

async function askSpoken(chunks, voice) {
  const body = new FormData();
  if (chat) body.append("chat", chat);
  body.append("lang", $("qlang").value);
  body.append("voice", voice);
  body.append("file", await toWav(new Blob(chunks)), "q.wav");
  return turn(() => api("/ask/voice", body));
}

// typed questions get text back; only a voice conversation is answered aloud
async function submit(e) {
  e.preventDefault();
  if ($("go").disabled) return;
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

$("newchat").onclick = () => { history.replaceState(null, "", location.pathname); side(false); stage(); markChat(); $("question").focus(); };
$("menu").onclick = () => side(!document.body.classList.contains("open"));
for (const id of ["qlang"]) {
  $(id).replaceChildren(...Object.entries(VOICE_LANGS).map(([k, v]) => el("option", v, {value:k})));
  $(id).value = "auto";
}
$("composer").onsubmit = submit;
$("question").onkeydown = e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("composer").requestSubmit(); } };
$("mic").onclick = mic;
$("talk").onclick = startVoice;
$("end").onclick = endVoice;
$("mute").onclick = mute;
$("orb").onclick = () => live?.skip?.();
$("question").oninput = sync;
onLogin = boot;
onLogout = endVoice;
boot();
