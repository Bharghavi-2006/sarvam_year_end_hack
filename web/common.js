// Shared by both pages. All document and model text goes through textContent; never innerHTML with data.
const $ = id => document.getElementById(id);
const LANGS = {"en-IN":"English","hi-IN":"Hindi","bn-IN":"Bengali","gu-IN":"Gujarati","kn-IN":"Kannada","ml-IN":"Malayalam",
  "mr-IN":"Marathi","od-IN":"Odia","pa-IN":"Punjabi","ta-IN":"Tamil","te-IN":"Telugu"};
// English plus the 22 scheduled languages, for questions by voice or text
const VOICE_LANGS = {auto:"Auto-detect", ...LANGS, "as-IN":"Assamese", "brx-IN":"Bodo", "doi-IN":"Dogri", "kok-IN":"Konkani",
  "ks-IN":"Kashmiri", "mai-IN":"Maithili", "mni-IN":"Manipuri", "ne-IN":"Nepali", "sa-IN":"Sanskrit", "sat-IN":"Santali",
  "sd-IN":"Sindhi", "ur-IN":"Urdu"};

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
const day = s => new Date(s).toLocaleDateString("en-IN", {day:"numeric", month:"short", year:"numeric"});

function answerBox(question, r) {
  const box = el("div", null, {class:"qa"});
  box.append(el("p", question, {class:"q", dir:"auto"}), el("p", r.answer, {lang:r.lang, dir:"auto"}));
  for (const q of r.quotes) {
    const p = el("p", null, {class:"src", lang:"en"});
    p.append(el("b", q.id.startsWith("doc:") ? "Your document" : q.title), el("br"), el("mark", `“${q.quote}”`));
    box.append(p);
  }
  if (r.audio) box.append(el("audio", null, {controls:"", src:`data:audio/wav;base64,${r.audio}`}));
  if (r.voice_note) box.append(el("p", r.voice_note, {class:"meta"}));
  box.append(el("p", `${r.checked === false ? "General reply, not checked against law. " : ""}Language: ${VOICE_LANGS[r.lang] || r.lang}`, {class:"meta"}));
  return box;
}

// login and account creation; each page supplies onLogin
let onLogin = () => {}, onLogout = () => {}, registering = false;
document.body.insertAdjacentHTML("beforeend", `<section id="auth" aria-labelledby="authtitle" hidden>
  <form id="authform">
    <h2 id="authtitle">Log in to NyaAI</h2>
    <label>Username <input id="username" autocomplete="username" required></label>
    <label>Password <input id="password" type="password" autocomplete="current-password" required></label>
    <p id="autherror" role="alert"></p>
    <button id="authgo" class="primary">Log in</button>
    <button type="button" id="authswitch">Create account</button>
  </form>
</section>`);

function showAuth() {
  onLogout();
  $("auth").hidden = false;
  $("username").focus();
}

$("authswitch").onclick = () => {
  registering = !registering;
  $("authtitle").textContent = registering ? "Create your NyaAI account" : "Log in to NyaAI";
  $("authgo").textContent = registering ? "Create account" : "Log in";
  $("authswitch").textContent = registering ? "I already have an account" : "Create account";
  $("password").autocomplete = registering ? "new-password" : "current-password";
  $("password").minLength = registering ? 8 : 0;
  $("autherror").textContent = "";
};

$("authform").onsubmit = async e => {
  e.preventDefault();
  $("authgo").disabled = true;
  try {
    await api(registering ? "/register" : "/login", {username:$("username").value, password:$("password").value});
    $("password").value = "";
    history.replaceState(null, "", location.pathname);
    await onLogin();
  } catch (err) { $("autherror").textContent = err.message; }
  $("authgo").disabled = false;
};

async function whoAmI() {
  $("who").textContent = (await api("/me")).user;
  $("auth").hidden = true;
}

$("logout").onclick = async () => { await api("/logout", {}); location.href = location.pathname; };  // reload clears everything shown
