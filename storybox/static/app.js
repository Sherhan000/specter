"use strict";
/* StoryBox — интерфейс. Всё общается с локальным сервером на 127.0.0.1. */

// ================= помощники =================
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const ico = (n, cls = "") => `<svg class="i ${cls}"><use href="#i-${n}"/></svg>`;
const mediaUrl = (rel, dl) => "/media/" + rel.split("/").map(encodeURIComponent).join("/") + (dl ? "?dl=1" : "");
const thumbUrl = (rel) => "/api/thumb?path=" + encodeURIComponent(rel);
const cssUrl = (u) => `url('${String(u).replace(/'/g, "%27")}')`;
const baseName = (p) => String(p || "").split(/[\\/]/).pop();
const round1 = (x) => Math.round(x * 10) / 10;
const pad2 = (n) => String(n).padStart(2, "0");
const hm = (d) => `${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
const fmtNum = (n) => (n == null ? "—" : Number(n).toLocaleString("ru-RU"));
const fmtSize = (b) => (b > 1e9 ? (b / 1e9).toFixed(1) + " ГБ" : b > 1e6 ? (b / 1e6).toFixed(1) + " МБ" : Math.max(1, Math.round(b / 1e3)) + " КБ");
const fmtDur = (s) => { s = Math.max(0, Math.round(s || 0)); return `${Math.floor(s / 60)}:${pad2(s % 60)}`; };
const fmtTc = (s) => { s = Math.max(0, s || 0); const m = Math.floor(s / 60); return `${m}:${(s - m * 60).toFixed(1).padStart(4, "0")}`; };
const fmtDate = (ts) => new Date(ts * 1000).toLocaleString("ru-RU", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
function dayDiff(ts) {
  const d = new Date(ts * 1000), n = new Date();
  return Math.round((new Date(d.getFullYear(), d.getMonth(), d.getDate()) - new Date(n.getFullYear(), n.getMonth(), n.getDate())) / 864e5);
}
function fmtWhen(ts) {
  const d = new Date(ts * 1000), k = dayDiff(ts);
  const day = k === 0 ? "сегодня" : k === 1 ? "завтра" : k === -1 ? "вчера" : d.toLocaleDateString("ru-RU", { day: "numeric", month: "short" });
  return `${day} в ${hm(d)}`;
}
function dayTitle(ts) {
  const k = dayDiff(ts);
  if (k === 0) return "Сегодня";
  if (k === 1) return "Завтра";
  if (k === -1) return "Вчера";
  return new Date(ts * 1000).toLocaleDateString("ru-RU", { weekday: "long", day: "numeric", month: "long" });
}
const toLocalInput = (d) => `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}T${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
const initials = (name) => (String(name || "?").trim().split(/\s+/).slice(0, 2).map((w) => w[0]).join("") || "?").toUpperCase();
const plural = (n, one, few, many) => { const a = n % 10, b = n % 100; return a === 1 && b !== 11 ? one : a >= 2 && a <= 4 && (b < 12 || b > 14) ? few : many; };
const kindOf = (p) => (/\.(mp3|m4a|wav|ogg|aac|opus|flac)$/i.test(p) ? "audio" : /\.(jpe?g|png|webp|gif|bmp)$/i.test(p) ? "image" : "video");
const isOdd = (i) => i.kind === "video" && i.vcodec && !["h264", "vp8", "vp9", "av1"].includes(i.vcodec);
const codecName = (c) => (c === "hevc" ? "H.265" : String(c || "").toUpperCase());

const URL_RE = /https?:\/\/[^\s<>"'«»]+/gi;
function findUrls(text) {
  const out = [];
  for (let m of String(text || "").match(URL_RE) || []) {
    m = m.replace(/[)\].,;:!?…]+$/, "");
    if (!out.includes(m)) out.push(m);
  }
  return out;
}
const SITES = [
  [/tiktok\.com$/, "TikTok", "#ff2d55"], [/instagram\.com$|instagr\.am$/, "Instagram", "#e1306c"],
  [/youtube\.com$|youtu\.be$/, "YouTube", "#ff3b30"], [/vk\.com$|vkvideo\.ru$|vk\.ru$/, "VK", "#2787f5"],
  [/(^|\.)x\.com$|twitter\.com$/, "X", "#e7e9ea"], [/facebook\.com$|fb\.watch$/, "Facebook", "#1877f2"],
  [/pinterest\./, "Pinterest", "#e60023"], [/reddit\.com$/, "Reddit", "#ff4500"], [/twitch\.tv$/, "Twitch", "#9146ff"],
  [/rutube\.ru$/, "Rutube", "#00a1e7"], [/dzen\.ru$/, "Дзен", "#e7e9ea"], [/ok\.ru$/, "OK", "#f7931e"],
  [/likee/, "Likee", "#ff6a3d"], [/threads\.(net|com)$/, "Threads", "#e7e9ea"], [/snapchat\.com$/, "Snapchat", "#fffc00"],
];
function siteOf(url) {
  let host = "";
  try { host = new URL(url).hostname.replace(/^(www|m|vm|vt)\./, ""); } catch { /* не ссылка */ }
  for (const [re, name, color] of SITES) if (re.test(host)) return { name, color, host };
  return { name: host || "Ссылка", color: "#7f889c", host };
}
const shortUrl = (u) => { try { const x = new URL(u); return (x.hostname.replace(/^www\./, "") + x.pathname).replace(/\/$/, ""); } catch { return u || ""; } };

let wakeUp = null;
const nap = (ms) => new Promise((r) => { wakeUp = r; setTimeout(r, ms); });
const LS = {
  get(k, d) { try { const v = localStorage.getItem("sb." + k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem("sb." + k, JSON.stringify(v)); } catch { /* приватный режим */ } },
};

async function api(path, opts = {}) {
  const o = { method: opts.method || "GET", headers: { "X-StoryBox": "1" } };
  if (opts.json !== undefined) {
    o.method = opts.method || "POST";
    o.headers["Content-Type"] = "application/json";
    o.body = JSON.stringify(opts.json);
  } else if (opts.form) {
    o.method = "POST";
    o.body = opts.form;
  }
  let r;
  try { r = await fetch(path, o); } catch { throw new Error("StoryBox не отвечает. Он запущен? (чёрное окно не закрыто?)"); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || `Ошибка ${r.status}`);
  return data;
}

function toast(msg, type = "", action = null) {
  const t = document.createElement("div");
  t.className = "toast " + type;
  t.innerHTML = ico(type === "ok" ? "check" : type === "err" ? "alert" : "bell") + `<div style="flex:1;min-width:0">${esc(msg)}</div>`;
  const close = () => { t.classList.add("out"); setTimeout(() => t.remove(), 300); };
  if (action) {
    const b = document.createElement("button");
    b.className = "btn sm ghost";
    b.textContent = action.label;
    b.onclick = () => { action.fn(); close(); };
    t.append(b);
  }
  t.addEventListener("click", (e) => { if (!e.target.closest("button")) close(); });
  $("#toasts").append(t);
  setTimeout(close, type === "err" ? 9000 : action ? 7000 : 4500);
}

async function guarded(btn, fn) {
  if (btn?.disabled) return undefined;
  if (btn) { btn.disabled = true; btn.classList.add("busy"); }
  try { return await fn(); } catch (e) { toast(e.message, "err"); return undefined; } finally { if (btn) { btn.disabled = false; btn.classList.remove("busy"); } }
}

// обновить список без пересоздания элементов (чтобы не дёргались анимации)
function keyed(box, items, key, create, update) {
  const old = new Map([...box.children].map((el) => [el.dataset.key, el]));
  let prev = null;
  for (const it of items) {
    const k = String(key(it));
    let el = old.get(k);
    if (el) old.delete(k);
    else { el = create(it); el.dataset.key = k; }
    update(el, it);
    const want = prev ? prev.nextSibling : box.firstChild;
    if (want !== el) box.insertBefore(el, want);
    prev = el;
  }
  old.forEach((el) => el.remove());
}
function setHTML(el, html) { if (el._h !== html) { el.innerHTML = html; el._h = html; } }
const barHTML = (sm) => `<div class="bar${sm ? " sm" : ""}"${sm ? ' data-sm="1"' : ""}><i></i></div>`;
function setBar(el, p, status) {
  const cls = `bar${el.dataset.sm ? " sm" : ""}${status === "error" ? " err" : status === "done" ? " done" : p < 0 ? " indet" : ""}`;
  if (el.className !== cls) el.className = cls;
  el.firstElementChild.style.width = (status === "done" || status === "error" ? 100 : Math.max(0, p || 0)) + "%";
}

// ================= состояние =================
const S = {
  page: "", status: null, settings: {}, tg: { authorized: false }, peers: [{ id: "me", title: "Мой профиль" }],
  library: [], libAt: 0, jobs: [], jobMap: new Map(), watch: new Map(), finishedAt: new Map(), handled: new Set(),
  hidden: new Set(LS.get("hidden", [])), best: null, pubJob: null,
};
const prefs = { catch: LS.get("catch", false), notify: LS.get("notify", false) };
const CLIP_OK = !!navigator.clipboard?.readText && !/firefox/i.test(navigator.userAgent);

// ================= разделы =================
const PAGES = ["studio", "editor", "publish", "planner", "stories", "analytics", "settings"];
const onEnter = {};
function route() {
  let p = location.hash.slice(1);
  if (!PAGES.includes(p)) p = "studio";
  if (p === S.page) return;
  S.page = p;
  $$(".page").forEach((el) => el.classList.toggle("on", el.id === "p-" + p));
  $$(".nav a").forEach((a) => a.classList.toggle("on", a.dataset.page === p));
  $(".main").scrollTop = 0;
  onEnter[p]?.();
  renderDock();
}
function go(p) { if (location.hash !== "#" + p) location.hash = p; route(); }
window.addEventListener("hashchange", route);

// ================= фоновые задачи =================
function runJob(id) {
  S.handled.add(id);
  return new Promise((resolve, reject) => { S.watch.set(id, { resolve, reject }); wakeUp?.(); });
}
async function jobLoop() {
  for (;;) {
    try { handleJobs(await api("/api/jobs")); } catch { /* сервер занят или перезапускается */ }
    await nap(S.jobs.some((j) => j.status === "running") || S.watch.size ? 600 : 2500);
  }
}
function handleJobs(list) {
  const prev = S.jobMap;
  S.jobs = list;
  S.jobMap = new Map(list.map((j) => [j.id, j]));
  for (const j of list) {
    if (j.status === "running") continue;
    const w = S.watch.get(j.id), old = prev.get(j.id);
    if (w) {
      S.watch.delete(j.id);
      S.finishedAt.set(j.id, Date.now());
      if (j.status === "done") w.resolve(j.result); else w.reject(new Error(j.error || "Что-то пошло не так"));
      jobFinished(j);
    } else if (old && old.status === "running") {
      S.finishedAt.set(j.id, Date.now());
      jobFinished(j);
    }
  }
  for (const [id, w] of S.watch) {
    if (prev.has(id) && !S.jobMap.has(id)) { S.watch.delete(id); w.reject(new Error("Задача прервалась: StoryBox перезапускался")); }
  }
  renderDock();
  renderQueue();
  renderPubStatus();
  updateTitle();
  if (S.page === "settings") renderJobsList();
}
function jobFinished(j) {
  setTimeout(renderDock, 6500);
  setTimeout(renderDock, 12500);
  if (j.status === "done" && ["download", "edit", "autopilot", "tg_download"].includes(j.kind)) loadLibrary(true);
  if (["autopilot", "publish"].includes(j.kind)) { refreshStatus(); if (S.page === "planner") loadPlanner(); }
  notify(j);
  if (!S.handled.has(j.id) && !(S.page === "studio" && ["download", "autopilot"].includes(j.kind))) {
    if (j.status === "done") toast(`${j.title}${j.data?.title ? " · " + j.data.title.slice(0, 50) : ""}: готово`, "ok");
    else toast(`${j.title}: ${j.error}`, "err");
  }
}
function notify(j) {
  if (!prefs.notify || !document.hidden || !("Notification" in window) || Notification.permission !== "granted") return;
  try {
    new Notification("StoryBox", { body: j.status === "done" ? `${j.title} — готово${j.data?.title ? ": " + j.data.title.slice(0, 60) : ""}` : `${j.title}: ${j.error}` });
  } catch { /* браузер не дал */ }
}
function updateTitle() {
  const run = S.jobs.filter((j) => j.status === "running");
  if (!run.length) { document.title = "StoryBox"; return; }
  const known = run.filter((j) => j.progress >= 0);
  document.title = known.length ? `${Math.round(known.reduce((a, j) => a + j.progress, 0) / known.length)}% · StoryBox` : "⏳ StoryBox";
}
const KIND_ICON = { download: "download", autopilot: "zap", edit: "scissors", publish: "send", tg_download: "stories", analytics: "chart" };
function renderDock() {
  const now = Date.now(), onStudio = S.page === "studio";
  const list = S.jobs.filter((j) => {
    if (onStudio && (j.kind === "download" || j.kind === "autopilot")) return false;
    if (j.status === "running") return true;
    const t = S.finishedAt.get(j.id);
    return t && now - t < (j.status === "error" ? 12000 : 6000);
  }).slice(0, 3);
  keyed($("#dock"), list, (j) => j.id, () => {
    const el = document.createElement("div");
    el.className = "dj";
    el.innerHTML = `<div class="h"><svg class="i"><use href="#i-clock"/></svg><b></b><span class="p"></span></div>${barHTML(true)}<div class="m"></div>`;
    return el;
  }, (el, j) => {
    el.classList.toggle("done", j.status === "done");
    el.classList.toggle("err", j.status === "error");
    $("use", el).setAttribute("href", "#i-" + (j.status === "done" ? "check" : j.status === "error" ? "alert" : KIND_ICON[j.kind] || "clock"));
    $("b", el).textContent = j.title + (j.data?.title ? " · " + j.data.title : "");
    $(".p", el).textContent = j.status === "running" && j.progress >= 0 ? Math.round(j.progress) + "%" : "";
    setBar($(".bar", el), j.progress, j.status);
    $(".m", el).textContent = j.status === "error" ? j.error : j.status === "done" ? "Готово" : j.message;
  });
}

// ================= СТУДИЯ =================
const linksEl = $("#links");
function autoGrow() { linksEl.style.height = "auto"; linksEl.style.height = Math.min(200, linksEl.scrollHeight) + "px"; }
function renderChips() {
  const urls = findUrls(linksEl.value);
  $("#link-chips").innerHTML = urls.map((u, i) => {
    const s = siteOf(u);
    const rest = shortUrl(u).slice(s.host.length) || "/";
    return `<span class="chip" title="${esc(u)}"><i class="sdot" style="background:${s.color}"></i><span class="site">${esc(s.name)}</span><span class="u">${esc(rest)}</span><button data-rm="${i}" title="Убрать">${ico("x")}</button></span>`;
  }).join("");
  return urls;
}
function flashLinks() { const b = $("#link-box"); b.classList.add("flash"); setTimeout(() => b.classList.remove("flash"), 900); }
function addLinks(urls) {
  const cur = findUrls(linksEl.value);
  urls.forEach((u) => cur.includes(u) || cur.push(u));
  linksEl.value = cur.join("\n");
  autoGrow(); renderChips(); flashLinks();
}
function takeLinks() {
  const urls = findUrls(linksEl.value);
  if (!urls.length) { linksEl.focus(); flashLinks(); throw new Error("Вставь ссылку, которая начинается с https://"); }
  return urls;
}
function clearLinks() { linksEl.value = ""; autoGrow(); renderChips(); }
linksEl.addEventListener("input", () => { autoGrow(); renderChips(); });
linksEl.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("#go-download").click(); } });
$("#link-chips").onclick = (e) => {
  const b = e.target.closest("[data-rm]");
  if (!b) return;
  const urls = findUrls(linksEl.value);
  urls.splice(Number(b.dataset.rm), 1);
  linksEl.value = urls.join("\n");
  autoGrow(); renderChips();
};
$("#links-paste").onclick = async () => {
  try {
    const t = await navigator.clipboard.readText();
    const u = findUrls(t);
    if (u.length) addLinks(u); else toast("В буфере нет ссылки");
  } catch { toast("Браузер не дал прочитать буфер. Нажми Ctrl+V в поле.", "err"); }
  linksEl.focus();
};

async function startDownload(urls, audio) {
  const { jobs: ids } = await api("/api/download", { json: { urls, audio } });
  ids.forEach((id) => runJob(id).then((res) => {
    if (S.page === "studio" && !document.hidden) return; // и так видно в очереди
    const f = res.files?.[0], title = S.jobMap.get(id)?.data?.title || res.info?.title || "";
    toast(`Скачано${title ? ": " + title.slice(0, 60) : ""}`, "ok", f && kindOf(f) !== "audio" ? { label: "Монтаж", fn: () => openEditor(f) } : null);
  }).catch((e) => { if (S.page !== "studio") toast(e.message, "err"); }));
  return ids;
}
$("#go-download").onclick = (e) => guarded(e.currentTarget, async () => { await startDownload(takeLinks(), false); clearLinks(); });
$("#go-audio").onclick = (e) => guarded(e.currentTarget, async () => { await startDownload(takeLinks(), true); clearLinks(); });
$("#go-auto").onclick = (e) => guarded(e.currentTarget, async () => { if (await startAutopilot(takeLinks())) clearLinks(); });

// ---- настройки «В историю» ----
const AP = Object.assign({ when: "now", spread: null, peer: "me", caption: null, split: true, mark: false, pin: false }, LS.get("ap", {}));
if (AP.when === "custom") AP.when = "now"; // своё время не запоминаем — оно устаревает
function apSave() { LS.set("ap", { ...AP, when: AP.when === "custom" ? "now" : AP.when }); }
function apSync() {
  $$("#ap-when button").forEach((b) => b.classList.toggle("on", b.dataset.v === AP.when));
  $("#ap-at").classList.toggle("hidden", AP.when !== "custom");
  $("#ap-best-hint").textContent = AP.when === "best" ? bestHint() : "";
  $("#ap-spread").value = String(AP.spread ?? S.settings.spread_min ?? 0);
  $("#ap-caption").value = AP.caption ?? S.settings.caption_mode ?? "author";
  $("#ap-split").checked = AP.split;
  $("#ap-mark").checked = AP.mark;
  $("#ap-pin").checked = AP.pin;
  if (S.peers.some((p) => p.id === AP.peer)) $("#ap-peer").value = AP.peer;
}
$("#ap-when").onclick = (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  AP.when = b.dataset.v;
  if (AP.when === "custom" && !$("#ap-at").value) $("#ap-at").value = toLocalInput(new Date(Date.now() + 3600e3));
  apSave(); apSync();
  if (AP.when === "best") loadBest();
};
$("#ap-spread").onchange = (e) => { AP.spread = Number(e.target.value); apSave(); };
$("#ap-caption").onchange = (e) => { AP.caption = e.target.value; apSave(); };
$("#ap-peer").onchange = (e) => { AP.peer = e.target.value; apSave(); loadBest(); };
$("#ap-split").onchange = (e) => { AP.split = e.target.checked; apSave(); };
$("#ap-pin").onchange = (e) => { AP.pin = e.target.checked; apSave(); };
$("#ap-mark").onchange = (e) => {
  if (e.target.checked && !S.settings.watermark) {
    e.target.checked = false;
    toast("Сначала впиши свой водяной знак в Настройках", "err", { label: "Настройки", fn: () => go("settings") });
  }
  AP.mark = e.target.checked; apSave();
};

function whenValue(mode, input) {
  if (mode === "now") return null;
  if (mode === "best") return "best";
  if (!input.value) throw new Error("Выбери дату и время публикации");
  const ts = Math.round(new Date(input.value).getTime() / 1000);
  if (ts < Date.now() / 1000 + 30) throw new Error("Это время уже прошло — выбери позже");
  return ts;
}
async function startAutopilot(urls) {
  const when = whenValue(AP.when, $("#ap-at"));
  const spread = Number($("#ap-spread").value) || 0;
  if (!when && !S.tg.authorized) {
    toast("Чтобы выложить сразу, подключи Telegram. Или выбери «Лучшее время» — история встанет в расписание.", "err", { label: "Подключить", fn: () => go("settings") });
    return null;
  }
  if ($("#ap-mark").checked && !S.settings.watermark) throw new Error("Сначала впиши водяной знак в Настройках");
  const { job } = await api("/api/autopilot", { json: {
    urls, when, spread_min: spread, peer: $("#ap-peer").value, caption_mode: $("#ap-caption").value,
    caption: S.settings.caption_custom || "", split: $("#ap-split").checked, watermark: $("#ap-mark").checked,
    pinned: $("#ap-pin").checked, fit: "blur", privacy: "all", period: 24 } });
  runJob(job).then((r) => {
    const sch = r.items.filter((i) => i.status === "scheduled").length;
    toast(`Автопилот: готово ${r.ok} из ${r.total}${sch ? ` · ${sch} в расписании` : ""}`, "ok", sch ? { label: "Планировщик", fn: () => go("planner") } : null);
    refreshStatus();
  }).catch((e) => toast(e.message, "err"));
  return job;
}

// ---- очередь ----
const AP_TAG = {
  wait: ["", "Ждёт"], download: ["run", "Скачивание"], prepare: ["run", "Подготовка"], publish: ["run", "Публикация"],
  done: ["ok", "Выложено"], scheduled: ["plan", "В расписании"], error: ["err", "Ошибка"],
};
function studioJobs() { return S.jobs.filter((j) => (j.kind === "download" || j.kind === "autopilot") && !S.hidden.has(j.id)); }
function hideJobs(ids) { ids.forEach((id) => S.hidden.add(id)); LS.set("hidden", [...S.hidden].slice(-300)); renderQueue(); }
function emptyQueue() {
  return `<div class="q-empty">
    <div class="how">
      <div><b><i class="n">1</i>Скопируй ссылку</b><span class="muted sm">В TikTok, Instagram или YouTube: «Поделиться» → «Копировать ссылку»</span></div>
      <div><b><i class="n">2</i>Вставь сюда</b><span class="muted sm">Ctrl+V в любом месте окна. Можно сразу пачкой — каждая ссылка с новой строки</span></div>
      <div><b><i class="n">3</i>Готово</b><span class="muted sm">«Скачать» — на компьютер. «В историю» — сразу в Telegram, даже серией</span></div>
    </div>
    ${CLIP_OK && !prefs.catch ? `<div class="promo">${ico("sparkles")}<span><b>Попробуй «Ловить ссылки из буфера».</b> Скопировал ссылку в телефоне или браузере — вернулся в StoryBox, и он сам предложит её скачать.</span><button class="btn sm magic" data-promo-catch>Включить</button></div>` : ""}
  </div>`;
}
function renderQueue() {
  if (S.page !== "studio") return;
  const list = studioJobs();
  const box = $("#queue");
  $("#q-clear").classList.toggle("hidden", !list.some((j) => j.status !== "running"));
  if (!list.length) {
    if (!box.querySelector(".q-empty") || box._promo !== prefs.catch) { box.innerHTML = emptyQueue(); box._promo = prefs.catch; }
    return;
  }
  keyed(box, list, (j) => j.id, createQi, updateQi);
}
function createQi(j) {
  const el = document.createElement("div");
  el.className = "card qi";
  el.innerHTML = `<div class="th">${ico(j.kind === "autopilot" ? "zap" : "film")}</div>
    <div class="body">
      <div style="display:flex;gap:8px;align-items:center;min-width:0"><div class="t" style="flex:1"></div><span class="tag"></span><button class="icon-btn" data-hide="${j.id}" title="Скрыть" style="width:28px;height:28px">${ico("x")}</button></div>
      <div class="u"></div>${barHTML()}<div class="msg"><span class="mt"></span><b class="mp"></b></div>
      <div class="ap-items"></div><div class="acts"></div>
    </div>`;
  return el;
}
function updateQi(el, j) {
  const d = j.data || {}, run = j.status === "running";
  el.classList.toggle("err", j.status === "error");
  $("[data-hide]", el).classList.toggle("hidden", run);
  setBar($(".bar", el), j.progress, j.status);
  $(".mp", el).textContent = run && j.progress >= 0 ? Math.round(j.progress) + "%" : "";
  const tag = $(".tag", el);
  if (j.kind === "download") {
    const s = siteOf(d.url);
    $(".t", el).textContent = d.title || `${s.name}${d.audio ? " · звук" : ""}`;
    $(".u", el).textContent = shortUrl(d.url);
    tag.className = "tag " + (run ? "" : j.status === "done" ? "ok" : "err");
    tag.innerHTML = run ? `<i class="sdot" style="background:${s.color}"></i>${esc(s.name)}` : j.status === "done" ? `${ico("check")}Готово` : `${ico("alert")}Ошибка`;
    const files = j.result?.files || [];
    $(".mt", el).textContent = run ? j.message : j.status === "error" ? j.error : files.length > 1 ? `Скачано ${files.length} ${plural(files.length, "файл", "файла", "файлов")}` : "Скачано на компьютер";
    // обложка
    const local = files.find((f) => kindOf(f) !== "audio");
    const src = local ? thumbUrl(local) : d.thumbnail || "";
    if (src && el._thumb !== src) {
      el._thumb = src;
      $(".th", el).innerHTML = `<img src="${esc(src)}" referrerpolicy="no-referrer" alt="" onerror="this.remove()">`;
    } else if (!src && j.status === "done" && files.length && kindOf(files[0]) === "audio") setHTML($(".th", el), ico("music"));
    let acts = "";
    if (j.status === "done") acts = files.slice(0, 3).map((f) => fileActs(f)).join('<span style="flex-basis:100%"></span>');
    else if (j.status === "error") acts = `<button class="btn sm ghost" data-retry="${esc(d.url || "")}" data-audio="${d.audio ? 1 : 0}" data-job="${j.id}">${ico("refresh")}Повторить</button>`;
    setHTML($(".acts", el), acts);
  } else {
    const items = d.items || [];
    const cnt = (st) => items.filter((i) => i.status === st).length;
    $(".t", el).textContent = `Автопилот · ${items.length || "…"} ${plural(items.length, "ссылка", "ссылки", "ссылок")}`;
    $(".u", el).textContent = [cnt("done") && `выложено ${cnt("done")}`, cnt("scheduled") && `в расписании ${cnt("scheduled")}`, cnt("error") && `ошибок ${cnt("error")}`].filter(Boolean).join(" · ") || "Скачаю, подготовлю и выложу";
    tag.className = "tag " + (run ? "run" : j.status === "done" ? "ok" : "err");
    tag.innerHTML = run ? `${ico("zap")}Работает` : j.status === "done" ? `${ico("check")}Готово` : `${ico("alert")}Ошибка`;
    $(".mt", el).textContent = run ? j.message : j.status === "error" ? j.error : "Всё сделано";
    const th = items.find((i) => i.thumbnail)?.thumbnail;
    if (th && el._thumb !== th) { el._thumb = th; $(".th", el).innerHTML = `<img src="${esc(th)}" referrerpolicy="no-referrer" alt="" onerror="this.remove()">`; }
    keyed($(".ap-items", el), items.map((it, i) => ({ ...it, i })), (it) => it.i, () => {
      const r = document.createElement("div");
      r.className = "ap-it";
      r.innerHTML = `<div class="th">${ico("film")}</div><div style="min-width:0;display:flex;flex-direction:column;gap:4px"><div class="t"></div><div class="m"></div>${barHTML(true)}</div><span class="tag"></span>`;
      return r;
    }, (r, it) => {
      $(".t", r).textContent = it.title || shortUrl(it.url);
      $(".m", r).textContent = it.status === "error" ? it.error : it.status === "scheduled" ? `Выйдет ${fmtWhen(it.run_at)}${it.parts > 1 ? ` · ${it.parts} части` : ""}` : it.msg;
      const [c, l] = AP_TAG[it.status] || ["", it.status];
      const tg = $(".tag", r);
      tg.className = "tag " + c;
      tg.textContent = l;
      setBar($(".bar", r), it.status === "wait" ? 0 : it.progress, it.status === "error" ? "error" : ["done", "scheduled"].includes(it.status) ? "done" : "running");
      if (it.thumbnail && r._thumb !== it.thumbnail) { r._thumb = it.thumbnail; $(".th", r).innerHTML = `<img src="${esc(it.thumbnail)}" referrerpolicy="no-referrer" alt="" onerror="this.remove()">`; }
    });
    const bad = items.filter((i) => i.status === "error").map((i) => i.url);
    setHTML($(".acts", el), !run && bad.length ? `<button class="btn sm ghost" data-apretry="${esc(JSON.stringify(bad))}">${ico("refresh")}Повторить ${bad.length} с ошибкой</button>` : "");
  }
}
function fileActs(rel) {
  const media = kindOf(rel) !== "audio";
  return [
    media ? `<button class="btn sm primary" data-edit="${esc(rel)}">${ico("scissors")}Монтаж</button>` : "",
    media ? `<button class="btn sm magic" data-pub="${esc(rel)}">${ico("send")}В историю</button>` : "",
    `<a class="btn sm ghost" href="${mediaUrl(rel, true)}" download>${ico("download")}На компьютер</a>`,
    `<button class="btn sm ghost" data-folder="${esc(rel.split("/")[0])}">${ico("folder")}Папка</button>`,
  ].join("");
}
$("#q-clear").onclick = () => hideJobs(studioJobs().filter((j) => j.status !== "running").map((j) => j.id));

// ---- правая колонка ----
function renderKpis() {
  const lib = S.library, today = new Date().setHours(0, 0, 0, 0) / 1000;
  const k = (v, l, s) => `<div class="kpi"><div class="v ${s ? "s" : ""}">${v}</div><div class="l">${l}</div></div>`;
  $("#kpis").innerHTML = k(fmtNum(lib.filter((i) => i.folder === "downloads" && i.mtime >= today).length), "скачано сегодня")
    + k(fmtNum(lib.length), "файлов в библиотеке")
    + k(fmtNum(S.status?.scheduled ?? 0), "в расписании")
    + k(S.best ? `${pad2(S.best.hour)}:00` : "—", S.best?.has_data ? "лучшее время для историй" : "лучшее время (пока примерно)");
}
function renderTgCard() {
  const t = S.tg, el = $("#tg-card");
  if (t.authorized) {
    el.innerHTML = `<div class="tgc"><div class="who"><span class="ava">${esc(initials(t.me.name))}</span><div style="min-width:0"><b>${esc(t.me.name)}</b><small class="muted">${t.me.username ? "@" + esc(t.me.username) : "Telegram подключён"}${t.me.premium ? " · ⭐ Premium" : ""}</small></div><span class="dot on" style="margin-left:auto"></span></div>
      <div class="row2"><a class="btn sm ghost" href="#stories">${ico("stories")}Истории</a><a class="btn sm ghost" href="#analytics">${ico("chart")}Статистика</a></div></div>`;
  } else {
    el.innerHTML = `<div class="tgc"><div class="who"><span class="ava muted-ava">${ico("send")}</span><div style="min-width:0"><b>Telegram не подключён</b><small class="muted">${esc(t.error || "Нужен, чтобы выкладывать истории и смотреть статистику")}</small></div></div>
      <a class="btn primary sm" href="#settings">Подключить за 2 минуты</a></div>`;
  }
}
function renderFresh() {
  const items = S.library.filter((i) => i.kind !== "audio").slice(0, 8);
  $("#fresh").innerHTML = items.length
    ? items.map((i) => `<button data-edit="${esc(i.path)}" title="${esc(i.name)}" style="background-image:${cssUrl(thumbUrl(i.path))}">${i.kind === "video" ? `<span class="d">${fmtDur(i.duration)}</span>` : ""}</button>`).join("")
    : `<div class="fresh-empty">Здесь появятся скачанные видео</div>`;
}
onEnter.studio = () => { renderQueue(); loadLibrary(); };

// ================= БИБЛИОТЕКА =================
async function loadLibrary(force) {
  if (!force && Date.now() - S.libAt < 4000) return;
  S.libAt = Date.now();
  try { S.library = await api("/api/library"); } catch { return; }
  renderLibrary(); renderFresh(); renderKpis(); renderPubStrip(); fillMusic();
  if (S.page === "publish") pubUpdate();
}
async function uploadFiles(files) {
  const fd = new FormData();
  [...files].forEach((f) => fd.append("files", f));
  if (![...fd.keys()].length) return [];
  toast(files.length > 1 ? `Загружаю ${files.length} ${plural(files.length, "файл", "файла", "файлов")}…` : "Загружаю файл…");
  const { files: saved } = await api("/api/upload", { form: fd });
  await loadLibrary(true);
  return saved;
}

// ================= МОНТАЖ =================
const OPS0 = {
  start: 0, end: null, aspect: "original", fit: "blur", rotate: 0, hflip: false, vflip: false, speed: 1, image_duration: 5,
  brightness: 0, contrast: 1, saturation: 1, fade_in: 0, fade_out: 0, mute: false, volume: 1, music: "", music_volume: 1,
  keep_original: false, text: "", text_pos: "bottom", text_size: 64, text_color: "#ffffff", text_bg: false, format: "mp4",
  quality: "", story_ready: false, watermark_on: false,
};
const NUM_OPS = new Set(["speed", "fade_in", "fade_out", "image_duration", "brightness", "contrast", "saturation", "volume", "music_volume", "text_size"]);
const LOOKS = {
  none: { brightness: 0, contrast: 1, saturation: 1 }, bright: { brightness: 0.08, contrast: 1.05, saturation: 1.15 },
  juicy: { brightness: 0.03, contrast: 1.1, saturation: 1.4 }, cinema: { brightness: -0.04, contrast: 1.25, saturation: 0.8 },
  soft: { brightness: 0.05, contrast: 0.88, saturation: 0.9 }, bw: { brightness: 0, contrast: 1.1, saturation: 0 },
};
const ASPECTS = { "9:16": [1080, 1920], "1:1": [1080, 1080], "4:5": [1080, 1350], "16:9": [1920, 1080] };
const ED = { item: null, ops: { ...OPS0 }, dur: 0, el: null, concat: null, filter: "", q: "", fw: 0, fh: 0 };

function renderLibrary() {
  const q = ED.q.toLowerCase();
  const items = S.library.filter((i) => (!ED.filter || i.folder === ED.filter) && (!q || i.name.toLowerCase().includes(q)));
  const box = $("#lib-list");
  if (!items.length) {
    box.innerHTML = `<div class="lib-empty">${S.library.length ? "Ничего не нашлось" : "Пока пусто.<br>Скачай видео в Студии<br>или перетащи файл в окно."}</div>`;
    return;
  }
  box.innerHTML = items.map((i) => {
    const ord = ED.concat ? ED.concat.indexOf(i.path) : -1;
    const sel = ED.concat ? ord >= 0 : ED.item?.path === i.path;
    const bg = i.kind === "audio" ? "" : ` style="background-image:${cssUrl(thumbUrl(i.path))}"`;
    return `<button class="li ${sel ? "sel" : ""}" data-path="${esc(i.path)}" title="${esc(i.name)}">
      ${ord >= 0 ? `<span class="ord">${ord + 1}</span>` : ""}
      <div class="th"${bg}>${i.kind === "audio" ? ico("music") : `<span class="k">${ico(i.kind === "image" ? "image" : "film")}</span>`}
        ${i.kind === "video" ? `<span class="d">${fmtDur(i.duration)}</span>` : ""}${isOdd(i) ? `<span class="w">${esc(codecName(i.vcodec))}</span>` : ""}</div>
      <div class="nm">${esc(i.name)}</div></button>`;
  }).join("");
}
$("#lib-q").addEventListener("input", (e) => { ED.q = e.target.value; renderLibrary(); });
$("#lib-filter").onclick = (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  ED.filter = b.dataset.v;
  $$("#lib-filter button").forEach((x) => x.classList.toggle("on", x === b));
  renderLibrary();
};
$("#lib-list").onclick = (e) => {
  const li = e.target.closest(".li");
  if (!li) return;
  const item = S.library.find((x) => x.path === li.dataset.path);
  if (!item) return;
  if (ED.concat) {
    if (item.kind === "audio") return toast("Аудио нельзя склеивать с видео — добавь его как музыку во вкладке «Звук»", "err");
    const k = ED.concat.indexOf(item.path);
    if (k >= 0) ED.concat.splice(k, 1); else ED.concat.push(item.path);
    $("#concat-count").textContent = ED.concat.length;
    renderLibrary();
    return;
  }
  if (item.kind === "audio") {
    if (ED.item) { setOp("music", item.path); switchTab("sound"); toast("Добавил как музыку поверх видео", "ok"); } else toast("Это аудио. Открой видео и выбери этот файл как музыку.");
    return;
  }
  openEditor(item.path);
};
const libUpload = async (e) => {
  try {
    const f = await uploadFiles(e.target.files);
    const first = f.find((p) => kindOf(p) !== "audio");
    if (first) openEditor(first);
  } catch (er) { toast(er.message, "err"); }
  e.target.value = "";
};
$("#lib-upload").onchange = libUpload;
$("#ed-upload").onchange = libUpload;
$("#music-upload").onchange = async (e) => {
  try { const f = await uploadFiles(e.target.files); if (f[0]) setOp("music", f[0]); } catch (er) { toast(er.message, "err"); }
  e.target.value = "";
};
function fillMusic() {
  const sel = $("#o-music"), cur = ED.ops.music || "";
  const list = S.library.filter((i) => i.kind === "audio" || (i.kind === "video" && i.has_audio && i.path !== ED.item?.path));
  sel.innerHTML = `<option value="">Без музыки</option>` + list.map((i) => `<option value="${esc(i.path)}">${i.kind === "audio" ? "♪" : "🎬"} ${esc(i.name)}</option>`).join("");
  sel.value = cur;
}

// ---- склейка ----
$("#concat-toggle").onclick = () => {
  ED.concat = ED.concat ? null : [];
  $("#concat-box").classList.toggle("hidden", !ED.concat);
  $("#concat-toggle").innerHTML = ED.concat ? `${ico("x")}Отменить склейку` : `${ico("layers")}Склеить несколько`;
  $("#concat-count").textContent = 0;
  renderLibrary();
};
$("#concat-go").onclick = (e) => guarded(e.currentTarget, async () => {
  if (!ED.concat || ED.concat.length < 2) throw new Error("Выбери хотя бы 2 файла по порядку");
  const { job } = await api("/api/concat", { json: { paths: ED.concat, aspect: $("#concat-aspect").value, fit: $("#concat-fit").value, story_ready: $("#concat-story").checked } });
  const res = await runJob(job);
  $("#concat-toggle").click();
  await loadLibrary(true);
  await openEditor(res.path);
  showResult(res);
});

// ---- открыть файл ----
async function openEditor(path) {
  go("editor");
  let item = S.library.find((i) => i.path === path);
  if (!item) { await loadLibrary(true); item = S.library.find((i) => i.path === path); }
  if (!item) return toast("Файл не найден — возможно, его удалили", "err");
  if (item.kind === "audio") return toast("Это аудио. Открой видео и добавь его как музыку.");
  ED.item = item;
  ED.dur = item.duration || 0;
  ED.ops = { ...OPS0, end: item.kind === "video" && ED.dur ? round1(ED.dur) : null, format: item.kind === "image" ? "jpg" : "mp4" };
  $("#ed-empty").classList.add("hidden");
  $("#ed-stage").classList.remove("hidden");
  $("#ed-tools").classList.remove("hidden");
  $("#ed-result").innerHTML = "";
  $("#ed-name").textContent = item.name;
  $("#ed-meta").innerHTML = [
    `<span class="tag">${item.kind === "image" ? "Фото" : ico("clock") + fmtDur(item.duration)}</span>`,
    item.width ? `<span class="tag">${item.width}×${item.height}</span>` : "",
    `<span class="tag">${fmtSize(item.size)}</span>`,
    item.kind === "video" && !item.has_audio ? `<span class="tag">без звука</span>` : "",
    isOdd(item) ? `<span class="tag warn" title="Не все программы и браузеры открывают этот формат">${esc(codecName(item.vcodec))}</span>` : "",
  ].join("");
  const save = $("#ed-save");
  save.href = mediaUrl(item.path, true);
  save.setAttribute("download", item.name);
  $$("#p-editor .video-only").forEach((el) => el.classList.toggle("hidden", item.kind !== "video"));
  $$("#p-editor .image-only").forEach((el) => el.classList.toggle("hidden", item.kind !== "image"));
  $("#ed-verr").classList.add("hidden");
  const th = thumbUrl(item.path);
  $("#ed-blur").src = th;
  $("#looks").style.setProperty("--look-img", cssUrl(th));
  const box = $("#ed-media");
  box.innerHTML = item.kind === "image"
    ? `<img class="main-m" src="${mediaUrl(item.path)}" alt="">`
    : `<video class="main-m" src="${mediaUrl(item.path)}" playsinline preload="auto"></video>`;
  ED.el = $(".main-m", box);
  if (item.kind === "video") bindVideo(ED.el);
  fillMusic(); renderLibrary(); syncControls(); preview(); drawTimeline();
}
function closeEditor() {
  ED.item = null; ED.el = null;
  $("#ed-media").innerHTML = "";
  $("#ed-stage").classList.add("hidden");
  $("#ed-tools").classList.add("hidden");
  $("#ed-empty").classList.remove("hidden");
}

// ---- видео и таймлайн ----
function bindVideo(v) {
  v.addEventListener("loadedmetadata", () => {
    if (!ED.dur && Number.isFinite(v.duration)) { ED.dur = v.duration; ED.ops.end = round1(v.duration); }
    preview(); drawTimeline();
  });
  v.addEventListener("error", () => $("#ed-verr").classList.remove("hidden"));
  v.addEventListener("play", () => { playIcon(); requestAnimationFrame(tick); });
  v.addEventListener("pause", playIcon);
  v.addEventListener("timeupdate", () => { if (!v.paused) loopCheck(); drawHead(); });
  v.addEventListener("click", togglePlay);
}
function playIcon() { $("#ed-play use").setAttribute("href", ED.el && !ED.el.paused ? "#i-pause" : "#i-play"); }
function tick() { if (!ED.el || ED.el.paused || ED.el.tagName !== "VIDEO") return; loopCheck(); drawHead(); requestAnimationFrame(tick); }
function loopCheck() {
  const v = ED.el, a = ED.ops.start || 0, b = ED.ops.end ?? ED.dur;
  if (b && v.currentTime >= b - 0.03) v.currentTime = a;
}
function togglePlay() {
  const v = ED.el;
  if (!v || v.tagName !== "VIDEO") return;
  if (v.paused) {
    const a = ED.ops.start || 0, b = ED.ops.end ?? ED.dur;
    if (v.currentTime < a || (b && v.currentTime >= b - 0.05)) v.currentTime = a;
    v.play().catch(() => { /* браузер не дал */ });
  } else v.pause();
}
$("#ed-play").onclick = togglePlay;
const tl = $("#ed-tl");
const pct = (t) => (ED.dur ? Math.max(0, Math.min(100, (t / ED.dur) * 100)) : 0);
function drawTimeline() {
  if (ED.item?.kind !== "video") return;
  const a = ED.ops.start || 0, b = ED.ops.end ?? ED.dur;
  $("#tl-a").style.left = pct(a) + "%";
  $("#tl-b").style.left = pct(b) + "%";
  $("#tl-sel").style.left = pct(a) + "%";
  $("#tl-sel").style.width = Math.max(0, pct(b) - pct(a)) + "%";
  drawHead();
  trimInfo();
}
function drawHead() {
  const v = ED.el;
  if (!v || v.tagName !== "VIDEO") return;
  $("#tl-head").style.left = pct(v.currentTime) + "%";
  $("#ed-tc").textContent = `${fmtTc(v.currentTime)} / ${fmtDur(ED.dur)}`;
}
const timeAt = (e) => { const r = tl.getBoundingClientRect(); return Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * ED.dur; };
let drag = null;
tl.addEventListener("pointerdown", (e) => {
  if (!ED.dur || !ED.el) return;
  drag = e.target.id === "tl-a" ? "a" : e.target.id === "tl-b" ? "b" : "seek";
  tl.setPointerCapture(e.pointerId);
  moveDrag(e);
});
tl.addEventListener("pointermove", (e) => { if (drag) moveDrag(e); });
tl.addEventListener("pointerup", () => { drag = null; });
tl.addEventListener("pointercancel", () => { drag = null; });
function moveDrag(e) {
  const t = round1(timeAt(e)), v = ED.el;
  if (drag === "a") { ED.ops.start = Math.max(0, Math.min(t, (ED.ops.end ?? ED.dur) - 0.2)); v.currentTime = ED.ops.start; }
  else if (drag === "b") { ED.ops.end = Math.min(ED.dur, Math.max(t, (ED.ops.start || 0) + 0.2)); v.currentTime = ED.ops.end; }
  else v.currentTime = timeAt(e);
  drawTimeline();
}
$("#set-start").onclick = () => {
  const v = ED.el;
  if (!v || v.tagName !== "VIDEO") return;
  ED.ops.start = round1(Math.min(v.currentTime, (ED.ops.end ?? ED.dur) - 0.2));
  drawTimeline();
};
$("#set-end").onclick = () => {
  const v = ED.el;
  if (!v || v.tagName !== "VIDEO") return;
  ED.ops.end = round1(Math.max(v.currentTime, (ED.ops.start || 0) + 0.2));
  drawTimeline();
};
function trimInfo() {
  if (ED.item?.kind !== "video") return;
  const a = ED.ops.start || 0, b = ED.ops.end ?? ED.dur, len = Math.max(0, b - a) / (ED.ops.speed || 1);
  let s = `Отрезок ${fmtTc(a)} — ${fmtTc(b)} · длина результата <b>${len.toFixed(1)} с</b>`;
  if (ED.ops.story_ready && ED.ops.format === "mp4" && len > 60) s += ` · <span style="color:var(--warn)">для сторис обрежется до 60 с (или выложи через «Публикацию» — там будет серия)</span>`;
  $("#trim-len").innerHTML = s;
}

// ---- операции и живое превью ----
function setOp(k, v) {
  ED.ops[k] = v;
  if (k === "story_ready" && v) {
    ED.ops.aspect = "9:16";
    if (["gif", "mp3"].includes(ED.ops.format)) ED.ops.format = ED.item?.kind === "image" ? "jpg" : "mp4";
  }
  if (k === "format" && ["gif", "mp3"].includes(v)) ED.ops.story_ready = false;
  syncControls();
  preview();
}
function rangeFill(el) { el.style.setProperty("--p", ((el.value - el.min) / (el.max - el.min)) * 100 + "%"); }
function syncLabels() {
  const o = ED.ops;
  $("#v-brightness").textContent = (o.brightness > 0 ? "+" : "") + Number(o.brightness).toFixed(2);
  $("#v-contrast").textContent = Number(o.contrast).toFixed(2);
  $("#v-saturation").textContent = Number(o.saturation).toFixed(2);
  $("#v-volume").textContent = Math.round(o.volume * 100) + "%";
  $("#v-music_volume").textContent = Math.round(o.music_volume * 100) + "%";
  $("#v-text_size").textContent = o.text_size;
  $("#v-image_duration").textContent = o.image_duration + " с";
  $("#rot-v").textContent = o.rotate ? o.rotate + "°" : "";
  const near = (a, b) => Math.abs(a - b) < 0.011;
  $$("#looks button").forEach((b) => { const l = LOOKS[b.dataset.look]; b.classList.toggle("on", near(l.brightness, o.brightness) && near(l.contrast, o.contrast) && near(l.saturation, o.saturation)); });
}
function syncControls() {
  const o = ED.ops, it = ED.item;
  if (!it) return;
  $$("#ed-tools [data-op]").forEach((el) => {
    const k = el.dataset.op, v = o[k];
    if (el.classList.contains("seg") || el.classList.contains("swatches")) $$("button", el).forEach((b) => b.classList.toggle("on", String(b.dataset.v) === String(v ?? "")));
    else if (el.classList.contains("tog")) el.classList.toggle("on", !!v);
    else if (el.type === "checkbox") el.checked = !!v;
    else if (el.type === "range") { el.value = v; rangeFill(el); }
    else if (el.value !== String(v ?? "")) el.value = v ?? "";
  });
  $$('[data-op="format"] button').forEach((b) => {
    b.disabled = (b.dataset.v === "mp3" && !(it.kind === "video" && (it.has_audio || o.music)));
  });
  $$('[data-op="aspect"] button').forEach((b) => { b.disabled = o.story_ready && b.dataset.v !== "9:16"; });
  $(".vfmt").classList.toggle("hidden", o.format !== "mp4");
  const mark = S.settings.watermark || "";
  $("#mark-hint").textContent = mark ? `(${mark})` : "— сначала впиши его в Настройках";
  $('[data-op="watermark_on"]').disabled = !mark;
  syncLabels();
}
function outSize() {
  const it = ED.item, o = ED.ops;
  let w = it.width || 1080, h = it.height || 1920;
  if (o.rotate % 180) [w, h] = [h, w];
  if (o.story_ready) return { W: o.format === "mp4" ? 720 : 1080, H: o.format === "mp4" ? 1280 : 1920, fitted: true };
  if (ASPECTS[o.aspect]) { const [W, H] = ASPECTS[o.aspect]; return { W, H, fitted: true }; }
  const s = Math.min(1, 1920 / Math.max(w, h));
  return { W: Math.round(w * s), H: Math.round(h * s), fitted: false };
}
function layoutFrame() {
  if (!ED.item || !ED.el) return;
  const vp = $("#ed-viewport"), o = ED.ops;
  const { W, H, fitted } = outSize();
  const aw = Math.max(80, vp.clientWidth - 32), ah = Math.max(80, vp.clientHeight - 32);
  const fw = Math.min(aw, ah * (W / H)), fh = fw / (W / H);
  ED.fw = fw; ED.fh = fh;
  const fr = $("#ed-frame");
  fr.style.width = fw + "px";
  fr.style.height = fh + "px";
  fr.classList.toggle("fit-crop", fitted && o.fit === "crop");
  $("#ed-blur").classList.toggle("hidden", !(fitted && o.fit === "blur"));
  const el = ED.el, side = o.rotate % 180 !== 0;
  el.style.width = side ? fh + "px" : "100%";
  el.style.height = side ? fw + "px" : "100%";
  el.style.transform = `translate(-50%,-50%) scale(${o.hflip ? -1 : 1},${o.vflip ? -1 : 1}) rotate(${o.rotate}deg)`;
}
function preview() {
  const it = ED.item, o = ED.ops;
  if (!it || !ED.el) return;
  layoutFrame();
  const el = ED.el;
  el.style.filter = `brightness(${1 + o.brightness}) contrast(${o.contrast}) saturate(${o.saturation})`;
  if (el.tagName === "VIDEO") { el.playbackRate = o.speed; el.muted = o.mute; el.volume = Math.min(1, o.volume); }
  const tx = $("#ed-text"), text = (o.text || "").trim();
  tx.classList.toggle("hidden", !text || o.format === "mp3");
  if (text) {
    tx.className = `txt-ov ${o.text_pos}${o.text_bg ? " bg" : ""}`;
    tx.style.fontSize = (o.text_size * ED.fw) / 1080 + "px";
    tx.style.color = o.text_color;
    tx.innerHTML = text.split("\n").map((l) => `<span>${esc(l)}</span>`).join("<br>");
  }
  const mk = $("#ed-mark"), mark = o.watermark_on && S.settings.watermark;
  mk.classList.toggle("hidden", !mark || o.format === "mp3");
  if (mark) { mk.textContent = S.settings.watermark; mk.style.fontSize = ED.fw * 0.034 + "px"; }
  $$("#p-editor .music-on").forEach((x) => x.classList.toggle("hidden", !o.music || (x.classList.contains("video-only") && it.kind !== "video")));
  drawTimeline();
}
new ResizeObserver(() => preview()).observe($("#ed-viewport"));

$("#ed-tools").addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b || b.disabled) return;
  const group = b.parentElement?.closest(".seg[data-op], .swatches[data-op]");
  if (group && b.dataset.v !== undefined) { const k = group.dataset.op; setOp(k, NUM_OPS.has(k) ? Number(b.dataset.v) : b.dataset.v); return; }
  if (b.classList.contains("tog")) { setOp(b.dataset.op, !ED.ops[b.dataset.op]); return; }
  if (b.dataset.look) { Object.assign(ED.ops, LOOKS[b.dataset.look]); syncControls(); preview(); return; }
  if (b.dataset.t) switchTab(b.dataset.t);
});
$("#ed-tools").addEventListener("input", (e) => {
  const el = e.target, k = el.dataset?.op;
  if (!k) return;
  if (el.type === "checkbox") setOp(k, el.checked);
  else if (el.type === "range") { ED.ops[k] = Number(el.value); rangeFill(el); syncLabels(); preview(); }
  else setOp(k, NUM_OPS.has(k) ? Number(el.value) : el.value);
});
function switchTab(t) {
  $$("#tool-tabs button").forEach((b) => b.classList.toggle("on", b.dataset.t === t));
  $$(".tool-pane").forEach((p) => p.classList.toggle("on", p.dataset.t === t));
}
$("#rot-l").onclick = () => setOp("rotate", (ED.ops.rotate + 270) % 360);
$("#rot-r").onclick = () => setOp("rotate", (ED.ops.rotate + 90) % 360);
$("#pr-story").onclick = () => {
  Object.assign(ED.ops, { aspect: "9:16", fit: "blur", story_ready: true, format: ED.item?.kind === "image" ? "jpg" : "mp4" });
  syncControls(); preview(); switchTab("export");
  toast("Готово для сторис: 9:16, до 60 секунд. Жми «Сохранить результат».", "ok");
};
$("#pr-square").onclick = () => { Object.assign(ED.ops, { aspect: "1:1", fit: "crop", story_ready: false }); syncControls(); preview(); };
$("#pr-reset").onclick = () => {
  if (!ED.item) return;
  ED.ops = { ...OPS0, end: ED.item.kind === "video" && ED.dur ? round1(ED.dur) : null, format: ED.item.kind === "image" ? "jpg" : "mp4" };
  syncControls(); preview();
};

function payload(extra = {}) {
  const o = { ...ED.ops, ...extra };
  o.watermark = o.watermark_on ? S.settings.watermark || "" : "";
  delete o.watermark_on;
  if (ED.item.kind === "video" && o.end != null && o.end >= ED.dur - 0.05) o.end = null;
  return { path: ED.item.path, ops: o };
}
$("#ed-go").onclick = (e) => guarded(e.currentTarget, async () => {
  if (!ED.item) return;
  ED.el?.pause?.();
  const { job } = await api("/api/edit", { json: payload() });
  showResult(await runJob(job));
});
$("#qa-frame").onclick = (e) => guarded(e.currentTarget, async () => {
  if (!ED.item) return;
  const t = ED.el?.tagName === "VIDEO" ? ED.el.currentTime : 0;
  const { job } = await api("/api/edit", { json: payload({ format: "jpg", story_ready: false, start: t, end: null }) });
  showResult(await runJob(job));
});
$("#qa-mp3").onclick = (e) => guarded(e.currentTarget, async () => {
  if (!ED.item) return;
  const { job } = await api("/api/extract_audio", { json: { path: ED.item.path } });
  showResult(await runJob(job));
});
$("#qa-publish").onclick = () => ED.item && openPublish(ED.item.path);
$("#ed-delete").onclick = () => guarded(null, async () => {
  if (!ED.item || !confirm(`Удалить «${ED.item.name}» с компьютера?`)) return;
  await api("/api/library/delete", { json: { path: ED.item.path } });
  toast("Файл удалён", "ok");
  closeEditor();
  loadLibrary(true);
});
$("#ed-convert").onclick = (e) => guarded(e.currentTarget, async () => {
  const { job } = await api("/api/convert", { json: { path: ED.item.path } });
  const res = await runJob(job);
  await loadLibrary(true);
  await openEditor(res.path);
  toast("Готово — теперь это обычный MP4", "ok");
});
function showResult(res) {
  loadLibrary(true);
  const media = kindOf(res.path) !== "audio";
  $("#ed-result").innerHTML = `<div class="card result">
    <div class="th" style="${media ? `background-image:${cssUrl(thumbUrl(res.path))}` : ""}">${media ? "" : ico("music")}</div>
    <div class="rb"><b>Готово: ${esc(res.name || baseName(res.path))}</b><div class="acts">
      ${media ? `<button class="btn sm ghost" data-edit="${esc(res.path)}">${ico("scissors")}Открыть</button><button class="btn sm magic" data-pub="${esc(res.path)}">${ico("send")}В историю</button>` : ""}
      <a class="btn sm primary" href="${mediaUrl(res.path, true)}" download>${ico("download")}На компьютер</a>
      <button class="btn sm ghost" data-folder="${esc(res.path.split("/")[0])}">${ico("folder")}Папка</button></div></div></div>`;
  toast("Готово!", "ok");
}
onEnter.editor = () => { loadLibrary(); requestAnimationFrame(() => preview()); };

// ================= ПУБЛИКАЦИЯ =================
const PUB = { path: null, when: "now" };
const pubItems = () => S.library.filter((i) => i.kind === "video" || i.kind === "image");
function renderPubStrip() {
  const items = pubItems().slice(0, 60);
  if (PUB.path && !items.some((i) => i.path === PUB.path)) { const it = S.library.find((i) => i.path === PUB.path); if (it) items.unshift(it); }
  $("#pub-strip").innerHTML = items.length
    ? items.map((i) => `<button data-pick="${esc(i.path)}" class="${i.path === PUB.path ? "on" : ""}" title="${esc(i.name)}"><div class="th" style="background-image:${cssUrl(thumbUrl(i.path))}">${i.kind === "video" ? `<span class="d">${fmtDur(i.duration)}</span>` : ""}</div></button>`).join("")
    : `<div class="strip-empty">Файлов пока нет — скачай видео в Студии или загрузи с компьютера.</div>`;
}
$("#pub-strip").onclick = (e) => { const b = e.target.closest("[data-pick]"); if (b) selectPub(b.dataset.pick); };
function selectPub(path) {
  PUB.path = path;
  $$("#pub-strip button").forEach((b) => b.classList.toggle("on", b.dataset.pick === path));
  pubUpdate();
}
function openPublish(path) { PUB.path = path; go("publish"); renderPubStrip(); pubUpdate(); }
$("#pub-upload").onchange = async (e) => {
  try { const f = await uploadFiles(e.target.files); if (f[0]) { PUB.path = f[0]; renderPubStrip(); pubUpdate(); } } catch (er) { toast(er.message, "err"); }
  e.target.value = "";
};
function pubMedia(it) {
  const box = $("#ph-media");
  if (box.dataset.path === (it?.path || "-")) return;
  box.dataset.path = it?.path || "-";
  if (!it) { box.innerHTML = `<div class="ph-empty">${ico("image")}Выбери файл</div>`; return; }
  box.innerHTML = it.kind === "image" ? `<img src="${mediaUrl(it.path)}" alt="">` : `<video src="${mediaUrl(it.path)}" autoplay muted loop playsinline></video>`;
  $("#ph-blur").src = thumbUrl(it.path);
}
function pubParts(it) {
  return it && it.kind === "video" && $("#pub-prepare").checked && $("#pub-split").checked && it.duration > 60 ? Math.ceil(it.duration / 59.5) : 1;
}
function pubUpdate() {
  const it = S.library.find((i) => i.path === PUB.path);
  pubMedia(it);
  const prep = $("#pub-prepare").checked, fit = $("#pub-fit").value;
  $(".screen").classList.toggle("crop", prep && fit === "crop");
  $("#ph-blur").classList.toggle("hidden", !it || !prep || fit !== "blur");
  const n = pubParts(it);
  $("#ph-bars").innerHTML = "<i></i>".repeat(Math.min(n, 12));
  const peer = S.peers.find((p) => p.id === $("#pub-peer").value) || S.peers[0];
  const name = peer.id === "me" && S.tg.me ? S.tg.me.name : peer.title;
  $("#ph-name").textContent = name;
  $("#ph-ava").textContent = initials(name);
  const cap = $("#pub-caption").value;
  $("#ph-cap").textContent = cap ? (n > 1 ? `${cap} (1/${n})` : cap) : "";
  const lim = S.tg.me?.premium ? 2048 : 200;
  $("#cap-count").textContent = `${cap.length} / ${lim}`;
  $("#cap-count").style.color = cap.length > lim ? "var(--err)" : "";
  $$("#pub-when button").forEach((b) => b.classList.toggle("on", b.dataset.v === PUB.when));
  $("#pub-at").classList.toggle("hidden", PUB.when !== "custom");
  $("#pub-best-hint").textContent = PUB.when === "best" ? bestHint() : "";
  const at = $("#pub-at").value ? new Date($("#pub-at").value).getTime() / 1000 : 0;
  $("#ph-when").textContent = PUB.when === "now" ? "сейчас" : PUB.when === "best" ? (S.best ? S.best.label : "в лучшее время") : at ? fmtWhen(at) : "позже";
  const series = n > 1 ? ` серию из ${n}` : "";
  $("#pub-go-t").textContent = PUB.when === "now" ? `Опубликовать${series}` : `Запланировать${series}`;
  const lines = [];
  if (!it) lines.push(["alert", "Выбери видео или фото в списке справа", true]);
  else {
    if (it.kind === "video") {
      if (n > 1) lines.push(["layers", `Видео ${fmtDur(it.duration)} → серия из ${n} историй по ~60 с, подряд`]);
      else if (it.duration > 60) lines.push(["alert", prep ? "Видео длиннее 60 с — будет обрезано до минуты. Включи «серией», чтобы выложить целиком" : "Видео длиннее 60 с: включи «Подготовить автоматически»", true]);
      else lines.push(["film", `Видео ${fmtDur(it.duration)}`]);
    } else lines.push(["image", "Фото — Telegram покажет его 5 секунд"]);
    if (prep) lines.push(["frame", "Подгоню под 9:16 (720×1280) — как любит Telegram"]);
    else if (isOdd(it)) lines.push(["alert", "Формат видео лучше подготовить — включи «Подготовить автоматически»", true]);
  }
  if (Number($("#pub-period").value) !== 24 && !S.tg.me?.premium) lines.push(["star", "Срок кроме 24 часов — только с Telegram Premium", true]);
  if (!S.tg.authorized && PUB.when === "now") lines.push(["alert", "Telegram не подключён — подключи в Настройках или поставь в расписание", true]);
  if ($("#pub-mark").checked && !S.settings.watermark) lines.push(["alert", "Водяной знак не задан — впиши его в Настройках", true]);
  if ($("#pub-peer").value !== "me" && $("#pub-privacy").value !== "all") lines.push(["users", "В каналах истории видят все подписчики"]);
  $("#ph-info").innerHTML = lines.map(([i, t, w]) => `<div class="line ${w ? "warn" : ""}">${ico(i)}<span>${esc(t)}</span></div>`).join("");
}
$(".pub-form").addEventListener("input", pubUpdate);
$(".pub-form").addEventListener("change", pubUpdate);
$("#pub-when").onclick = (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  PUB.when = b.dataset.v;
  if (PUB.when === "custom" && !$("#pub-at").value) $("#pub-at").value = toLocalInput(new Date(Date.now() + 3600e3));
  if (PUB.when === "best") loadBest();
  pubUpdate();
};
$("#pub-go").onclick = (e) => guarded(e.currentTarget, async () => {
  const it = S.library.find((i) => i.path === PUB.path);
  if (!it) throw new Error("Выбери файл");
  const when = whenValue(PUB.when, $("#pub-at"));
  if (!when && !S.tg.authorized) throw new Error("Сначала подключи Telegram в Настройках (или поставь в расписание)");
  const period = Number($("#pub-period").value);
  if (period !== 24 && S.tg.authorized && !S.tg.me.premium) throw new Error("Срок кроме 24 часов доступен только с Telegram Premium");
  const caption = $("#pub-caption").value, lim = S.tg.me?.premium || !S.tg.authorized ? 2048 : 200;
  if (caption.length > lim) throw new Error(`Подпись длиннее ${lim} символов`);
  if ($("#pub-mark").checked && !S.settings.watermark) throw new Error("Сначала впиши водяной знак в Настройках");
  const { job } = await api("/api/tg/publish", { json: {
    path: it.path, peer: $("#pub-peer").value, caption, privacy: $("#pub-privacy").value, period,
    pinned: $("#pub-pinned").checked, noforwards: $("#pub-noforwards").checked, prepare: $("#pub-prepare").checked,
    split: $("#pub-split").checked, fit: $("#pub-fit").value, watermark: $("#pub-mark").checked, when } });
  S.pubJob = job;
  renderPubStatus();
  const r = await runJob(job);
  if (r.scheduled) toast(`Запланировано ${fmtWhen(r.run_at)}${r.scheduled > 1 ? ` · ${r.scheduled} истории подряд` : ""}`, "ok", { label: "Планировщик", fn: () => go("planner") });
  else toast(r.published > 1 ? `Опубликована серия из ${r.published} историй 🎉` : "История опубликована 🎉", "ok");
  $("#pub-caption").value = "";
  pubUpdate();
  refreshStatus();
});
function renderPubStatus() {
  const box = $("#pub-status"), j = S.pubJob && S.jobMap.get(S.pubJob);
  if (!j) { box.innerHTML = ""; return; }
  if (j.status !== "running" && Date.now() - (S.finishedAt.get(j.id) || 0) > 6000) { S.pubJob = null; box.innerHTML = ""; return; }
  if (!box.firstElementChild) box.innerHTML = `<div class="pstat"><div class="msg" style="display:flex;justify-content:space-between;gap:10px"><span class="mt"></span><b class="mp"></b></div>${barHTML()}</div>`;
  $(".mt", box).textContent = j.status === "error" ? j.error : j.status === "done" ? "Готово!" : j.message;
  $(".mp", box).textContent = j.status === "running" && j.progress >= 0 ? Math.round(j.progress) + "%" : "";
  setBar($(".bar", box), j.progress, j.status);
}
onEnter.publish = () => {
  if (!PUB.path) PUB.path = pubItems()[0]?.path || null;
  renderPubStrip(); pubUpdate(); loadBest();
  loadLibrary().then(() => { if (!PUB.path) { PUB.path = pubItems()[0]?.path || null; renderPubStrip(); pubUpdate(); } });
};

// ---- лучшее время ----
async function loadBest() {
  try { S.best = await api("/api/best_time?peer=" + encodeURIComponent($("#ap-peer").value || "me")); } catch { return; }
  apSync(); renderKpis();
  if (S.page === "publish") pubUpdate();
}
function bestHint() {
  if (!S.best) return "Ближайший вечер, 19:00";
  return S.best.has_data
    ? `${S.best.label} — в это время твои истории набирают больше всего (в среднем ${fmtNum(S.best.avg)} просмотров)`
    : `${S.best.label} — статистики пока мало, ставлю на вечер. Обнови «Аналитику», и время станет точнее`;
}

// ================= ПЛАНИРОВЩИК =================
const ST_TAG = {
  pending: ["plan", "clock", "Ожидает"], running: ["run", "send", "Публикуется"], done: ["ok", "check", "Опубликовано"],
  error: ["err", "alert", "Ошибка"], missed: ["warn", "alert", "Пропущено"], canceled: ["", "x", "Отменено"],
};
async function loadPlanner() {
  let rows;
  try { rows = await api("/api/schedule"); } catch (e) { toast(e.message, "err"); return; }
  const live = (r) => r.status === "pending" || r.status === "running";
  const pend = rows.filter(live), fin = rows.filter((r) => !live(r));
  const k = (v, l, s) => `<div class="kpi"><div class="v ${s ? "s" : ""}">${v}</div><div class="l">${l}</div></div>`;
  $("#pl-kpis").innerHTML = k(fmtNum(pend.length), "в очереди") + k(pend[0] ? fmtWhen(pend[0].run_at) : "—", "следующая история", true)
    + k(fmtNum(rows.filter((r) => r.status === "done").length), "опубликовано") + k(fmtNum(rows.filter((r) => ["error", "missed"].includes(r.status)).length), "ошибок и пропусков");
  $("#pl-clear").classList.toggle("hidden", !fin.some((r) => ["done", "canceled"].includes(r.status)));
  if (!rows.length) {
    $("#pl-list").innerHTML = `<div class="empty-big"><div class="es-ico">${ico("calendar")}</div><h2>Пока ничего не запланировано</h2>
      <p>В Студии или Публикации выбери «Лучшее время» или «Своё» — история появится здесь и выйдет сама.</p><a class="btn primary" href="#studio">${ico("zap")}Открыть Студию</a></div>`;
    return;
  }
  const groups = [];
  for (const r of pend) {
    const t = dayTitle(r.run_at);
    if (!groups.length || groups[groups.length - 1].t !== t) groups.push({ t, rows: [] });
    groups[groups.length - 1].rows.push(r);
  }
  if (fin.length) groups.push({ t: "Завершённые", rows: fin, fin: true });
  $("#pl-list").innerHTML = groups.map((g) => `<div class="pl-day"><h3>${esc(g.t)}</h3><div class="pl-items">${g.rows.map((r) => plItem(r, g.fin)).join("")}</div></div>`).join("");
}
function plItem(r, fin) {
  const [cls, ic, label] = ST_TAG[r.status] || ["", "clock", r.status];
  const acts = r.status === "pending"
    ? `<button class="btn sm ghost" data-plrun="${r.id}" title="Выложить прямо сейчас">${ico("send")}Сейчас</button><button class="icon-btn danger" data-plcancel="${r.id}" title="Отменить">${ico("x")}</button>`
    : ["error", "missed"].includes(r.status) ? `<button class="btn sm ghost" data-plrun="${r.id}">${ico("refresh")}Повторить</button><button class="icon-btn" data-plcancel="${r.id}" title="Убрать">${ico("x")}</button>` : "";
  const sub = ["error", "missed"].includes(r.status) ? r.error || "Не получилось" : r.caption || "Без подписи";
  const peer = r.opts?.peer_id && r.opts.peer_id !== "me" ? (S.peers.find((p) => p.id === r.opts.peer_id)?.title || "канал") : "";
  return `<div class="card pl-it ${["done", "canceled"].includes(r.status) ? "dim" : ""}">
    <div class="tm">${hm(new Date(r.run_at * 1000))}</div>
    <div class="th" style="background-image:${cssUrl(thumbUrl(r.path))}"></div>
    <div style="min-width:0"><div class="t">${esc(r.title || baseName(r.path))}</div><div class="c">${fin ? esc(fmtWhen(r.run_at)) + " · " : ""}${peer ? esc(peer) + " · " : ""}${esc(sub)}</div></div>
    <span class="tag ${cls}">${ico(ic)}${label}</span><div class="acts">${acts}</div></div>`;
}
$("#pl-list").onclick = (e) => {
  const run = e.target.closest("[data-plrun]"), cancel = e.target.closest("[data-plcancel]");
  if (run) guarded(run, async () => {
    if (!S.tg.authorized) throw new Error("Сначала подключи Telegram в Настройках");
    await api("/api/schedule/run", { json: { id: Number(run.dataset.plrun) } });
    toast("Выкладываю…");
    setTimeout(loadPlanner, 1200);
  });
  if (cancel) guarded(cancel, async () => { await api("/api/schedule/cancel", { json: { id: Number(cancel.dataset.plcancel) } }); await loadPlanner(); refreshStatus(); });
};
$("#pl-clear").onclick = (e) => guarded(e.currentTarget, async () => { await api("/api/schedule/clear", { json: {} }); loadPlanner(); });
onEnter.planner = loadPlanner;

// ================= МОИ ИСТОРИИ =================
const STV = { list: [], filter: "", sel: new Set(), peer: "me", loaded: false };
const storyThumb = (peer, id) => `/api/tg/thumb?peer=${encodeURIComponent(peer)}&id=${id}`;
function tgGate(box, what) {
  box.innerHTML = `<div class="empty-big"><div class="es-ico">${ico("send")}</div><h2>Подключи Telegram</h2><p>${what}</p><a class="btn primary" href="#settings">Подключить</a></div>`;
}
async function loadStories() {
  if (!S.tg.authorized) { tgGate($("#st-grid"), "Чтобы увидеть свои истории — активные, в профиле и из архива."); return; }
  STV.peer = $("#st-peer").value;
  $("#st-grid").innerHTML = Array(10).fill('<div class="st skel"></div>').join("");
  try { STV.list = await api("/api/tg/stories?peer=" + encodeURIComponent(STV.peer)); } catch (er) { $("#st-grid").innerHTML = ""; throw er; }
  STV.loaded = true;
  STV.sel.clear();
  renderStories();
}
const stMatch = (s) => !STV.filter || (STV.filter === "active" ? s.active : STV.filter === "pinned" ? s.pinned : !s.active && !s.pinned);
function renderStories() {
  $("#st-bar").classList.remove("hidden");
  const L = STV.list;
  $("#stc-all").textContent = L.length;
  $("#stc-active").textContent = L.filter((s) => s.active).length;
  $("#stc-pinned").textContent = L.filter((s) => s.pinned).length;
  $("#stc-archive").textContent = L.filter((s) => !s.active && !s.pinned).length;
  $("#st-sel").textContent = STV.sel.size ? `(${STV.sel.size})` : "";
  const list = L.filter(stMatch);
  if (!list.length) { $("#st-grid").innerHTML = `<div class="empty-big" style="grid-column:1/-1"><h2>Историй нет</h2><p>${L.length ? "В этом фильтре пусто" : "Здесь появятся твои истории"}</p></div>`; return; }
  $("#st-grid").innerHTML = list.map((s) => `
    <div class="st ${STV.sel.has(s.id) ? "sel" : ""}" data-id="${s.id}" style="background-image:${cssUrl(storyThumb(STV.peer, s.id))}">
      <div class="ov"></div><div class="chk" title="Выбрать">${ico("check")}</div>
      <span class="tag stt ${s.active ? "ok" : s.pinned ? "plan" : ""}">${s.active ? "Активна" : s.pinned ? "В профиле" : "Архив"}</span>
      <div class="bot"><div class="d">${fmtDate(s.date)}</div><div class="s"><span>${ico("eye")}${fmtNum(s.views)}</span><span>${ico("heart")}${fmtNum(s.reactions_count)}</span>${s.kind === "video" ? `<span>${ico("film")}</span>` : ""}</div></div>
    </div>`).join("");
}
$("#st-load").onclick = (e) => guarded(e.currentTarget, loadStories);
$("#st-peer").onchange = () => guarded($("#st-load"), loadStories);
$("#st-filter").onclick = (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  STV.filter = b.dataset.v;
  $$("#st-filter button").forEach((x) => x.classList.toggle("on", x === b));
  renderStories();
};
$("#st-grid").onclick = (e) => {
  const card = e.target.closest(".st[data-id]");
  if (!card) return;
  const id = Number(card.dataset.id);
  if (e.target.closest(".chk")) {
    if (STV.sel.has(id)) STV.sel.delete(id); else STV.sel.add(id);
    card.classList.toggle("sel", STV.sel.has(id));
    $("#st-sel").textContent = STV.sel.size ? `(${STV.sel.size})` : "";
    return;
  }
  openStory(STV.list.find((s) => s.id === id));
};
$("#st-all").onclick = () => {
  const vis = STV.list.filter(stMatch).map((s) => s.id);
  const all = vis.every((id) => STV.sel.has(id));
  vis.forEach((id) => (all ? STV.sel.delete(id) : STV.sel.add(id)));
  renderStories();
};
async function downloadStories(ids) {
  if (!ids.length) throw new Error("Отметь истории галочкой или нажми «Выбрать все»");
  const { job } = await api("/api/tg/download", { json: { peer: STV.peer, ids } });
  const res = await runJob(job);
  toast(`Скачано: ${res.files.length}. Они в Монтаже, в разделе «Истории».`, "ok", res.files[0] ? { label: "Открыть", fn: () => openEditor(res.files[0]) } : null);
  return res;
}
$("#st-dl").onclick = (e) => guarded(e.currentTarget, () => downloadStories([...STV.sel]));
const PRIVACY = { all: "все", contacts: "контакты", close: "близкие друзья", selected: "выбранные люди" };
async function openStory(s) {
  if (!s) return;
  openModal(`<div class="sv">
    <div class="media" style="background-image:${cssUrl(storyThumb(STV.peer, s.id))}"></div>
    <div class="side2">
      <div><h2>История от ${fmtDate(s.date)}</h2>
        <div class="muted sm" style="margin-top:4px">${s.active ? "Активна до " + fmtDate(s.expire) : "Истекла"} · ${s.kind === "video" ? "Видео" : "Фото"} · Видят: ${PRIVACY[s.privacy] || s.privacy}</div></div>
      ${s.caption ? `<p>${esc(s.caption)}</p>` : ""}
      <div class="stats">
        <div class="stat"><b>${fmtNum(s.views)}</b><small>просмотров</small></div>
        <div class="stat"><b>${fmtNum(s.reactions_count)}</b><small>реакций</small></div>
        <div class="stat"><b>${fmtNum(s.forwards)}</b><small>пересылок</small></div>
      </div>
      ${s.reactions.length ? `<div class="emoji-row">${s.reactions.map((r) => `<span>${esc(r.emoji)} ${r.count}</span>`).join("")}</div>` : ""}
      <div class="btn-row"><button class="btn primary sm" id="m-dl">${ico("download")}Скачать</button><span id="m-files" class="btn-row"></span></div>
      <h3 style="margin-top:6px">Кто смотрел</h3>
      <div id="m-viewers" class="viewers muted">Загружаю…</div>
    </div></div>`);
  $("#m-dl").onclick = (e) => guarded(e.currentTarget, async () => {
    const res = await downloadStories([s.id]);
    const f = res.files[0];
    if (f) $("#m-files").innerHTML = `<button class="btn sm ghost" data-edit="${esc(f)}">${ico("scissors")}Монтаж</button><button class="btn sm magic" data-pub="${esc(f)}">${ico("send")}Выложить снова</button>`;
  });
  try {
    const r = await api(`/api/tg/viewers?peer=${encodeURIComponent(STV.peer)}&id=${s.id}`);
    const box = $("#m-viewers");
    if (!box) return;
    box.classList.remove("muted");
    box.innerHTML = (r.note ? `<p class="muted sm" style="margin-bottom:8px">${esc(r.note)}</p>` : "") + (r.viewers.length
      ? `<table class="tbl"><tr><th>Кто</th><th>Реакция</th><th>Когда</th></tr>${r.viewers.map((v) => `<tr><td><div class="vw"><span class="ava sm">${esc(initials(v.name))}</span><div class="nm"><b>${esc(v.name)}</b>${v.username ? `<small>@${esc(v.username)}</small>` : ""}</div></div></td><td>${esc(v.reaction)}</td><td class="muted">${v.date ? fmtDate(v.date) : ""}</td></tr>`).join("")}</table>`
      : `<p class="muted">Список зрителей недоступен. Telegram показывает его только пока история активна и ещё 24 часа после (с Premium — дольше). StoryBox сохраняет зрителей сам, пока открыт.</p>`);
  } catch (e) { const box = $("#m-viewers"); if (box) box.textContent = e.message; }
}
onEnter.stories = () => {
  if (!S.tg.authorized) { $("#st-bar").classList.add("hidden"); tgGate($("#st-grid"), "Чтобы увидеть свои истории — активные, в профиле и из архива."); return; }
  if (!STV.loaded) guarded($("#st-load"), loadStories);
};

// ================= АНАЛИТИКА =================
async function loadAnalytics() {
  if (!S.tg.authorized) { tgGate($("#an-body"), "Чтобы видеть просмотры, реакции и кто смотрит твои истории чаще всех."); return; }
  try { renderAnalytics(await api("/api/tg/analytics?peer=" + encodeURIComponent($("#an-peer").value))); } catch (e) { $("#an-body").innerHTML = `<div class="empty-big"><h2>Не получилось</h2><p>${esc(e.message)}</p></div>`; }
}
$("#an-peer").onchange = loadAnalytics;
$("#an-refresh").onclick = (e) => guarded(e.currentTarget, async () => {
  if (!S.tg.authorized) throw new Error("Сначала подключи Telegram в Настройках");
  const { job } = await api("/api/tg/refresh", { json: { peer: $("#an-peer").value } });
  renderAnalytics(await runJob(job));
  toast("Статистика обновлена", "ok");
  loadBest();
});
function renderAnalytics(a) {
  const body = $("#an-body");
  if (!a.totals.stories) {
    body.innerHTML = `<div class="empty-big"><div class="es-ico">${ico("chart")}</div><h2>Данных пока нет</h2><p>Нажми «Обновить данные» — StoryBox соберёт просмотры и зрителей твоих историй.</p></div>`;
    return;
  }
  const t = a.totals;
  const k = (v, l) => `<div class="kpi"><div class="v">${v}</div><div class="l">${l}</div></div>`;
  const best = a.best_hours[0];
  const maxSeen = Math.max(1, ...a.top_viewers.map((v) => v.seen));
  const medal = (i) => ["🥇", "🥈", "🥉"][i] || i + 1;
  body.innerHTML = `
    <div class="an-tiles">${k(fmtNum(t.stories), "историй")}${k(fmtNum(t.views), "просмотров всего")}${k(fmtNum(t.avg_views), "в среднем на историю")}${k(fmtNum(t.reactions), "реакций")}${k(fmtNum(t.unique_viewers), "разных зрителей")}</div>
    <div class="an-grid">
      <div class="card chart" id="an-chart">
        <div class="chart-head"><div><h2>Просмотры последних историй</h2><small class="muted">${a.series.length} последних, от старых к новым</small></div>
          <button class="btn ghost sm" id="an-table-t">${ico("table")}Таблица</button></div>
        <div id="an-svg"></div><div id="an-table" class="hidden"></div>
      </div>
      <div style="display:flex;flex-direction:column;gap:18px">
        <div class="card best">
          <h2>Лучшее время</h2>
          ${best ? `<div class="big">${pad2(best.hour)}:00</div><small class="muted">Истории, выложенные в это время, в среднем набирают ${fmtNum(best.avg)} просмотров (${best.count} ${plural(best.count, "история", "истории", "историй")})</small>
            ${a.best_hours.length > 1 ? `<div class="hours">${a.best_hours.slice(1).map((h) => `<span class="tag">${pad2(h.hour)}:00 · ${fmtNum(h.avg)}</span>`).join("")}</div>` : ""}
            <button class="btn magic sm" id="an-plan">${ico("calendar")}Публиковать в это время</button>` : `<small class="muted">Пока мало историй, чтобы понять</small>`}
        </div>
        ${a.emoji.length ? `<div class="card"><h2 style="margin-bottom:12px">Реакции</h2><div class="emoji-row">${a.emoji.map(([e, n]) => `<span>${esc(e)} ${fmtNum(n)}</span>`).join("")}</div></div>` : ""}
      </div>
    </div>
    <div class="an-grid even">
      <div class="card"><h2>Кто смотрит больше всех</h2>
        <small class="muted">Сколько твоих историй посмотрел человек (из ${t.stories_with_viewers}, по которым сохранён список зрителей)</small>
        ${a.top_viewers.length ? `<table class="tbl" style="margin-top:10px"><tr><th></th><th>Кто</th><th class="n">Историй</th><th class="n">Реакций</th><th>Последний раз</th></tr>
          ${a.top_viewers.slice(0, 50).map((v, i) => `<tr><td class="rank r${i + 1}">${medal(i)}</td><td><div class="vw"><span class="ava sm">${esc(initials(v.name))}</span><div class="nm"><b>${esc(v.name)}</b>${v.username ? `<small>@${esc(v.username)}</small>` : ""}</div></div></td>
            <td class="n"><div class="mini-wrap"><div class="mini" style="width:${Math.round((v.seen / maxSeen) * 60)}px"></div><span>${v.seen}</span></div></td><td class="n">${v.reacted || ""}</td><td class="muted">${v.last ? fmtDate(v.last) : ""}</td></tr>`).join("")}</table>`
        : `<p class="muted" style="margin-top:10px">Зрителей пока нет. Они появятся после «Обновить данные», пока истории свежие.</p>`}
      </div>
      <div class="card"><h2>Лучшие истории</h2>
        <table class="tbl" style="margin-top:10px"><tr><th>История</th><th class="n">Просмотры</th><th class="n">Реакции</th></tr>
        ${a.top_stories.map((s) => `<tr><td><div class="ts"><div class="th" style="background-image:${cssUrl(storyThumb($("#an-peer").value, s.id))}"></div><div><div>${fmtDate(s.date)}</div><small class="muted">${esc((s.caption || "").slice(0, 40))}</small></div></div></td><td class="n">${fmtNum(s.views)}</td><td class="n">${fmtNum(s.reactions)}</td></tr>`).join("")}</table>
      </div>
    </div>`;
  barChart($("#an-svg"), $("#an-chart"), a.series);
  $("#an-table").innerHTML = `<table class="tbl"><tr><th>Дата</th><th class="n">Просмотры</th><th class="n">Реакции</th><th>Подпись</th></tr>${a.series.slice().reverse().map((s) => `<tr><td>${fmtDate(s.date)}</td><td class="n">${fmtNum(s.views)}</td><td class="n">${fmtNum(s.reactions)}</td><td class="muted">${esc((s.caption || "").slice(0, 50))}</td></tr>`).join("")}</table>`;
  $("#an-table-t").onclick = () => { const on = $("#an-table").classList.toggle("hidden"); $("#an-svg").classList.toggle("hidden", !on); };
  const plan = $("#an-plan");
  if (plan) plan.onclick = () => { PUB.when = "best"; AP.when = "best"; apSave(); apSync(); go("publish"); };
}
function niceStep(raw) {
  const p = Math.pow(10, Math.floor(Math.log10(raw || 1))), f = raw / p;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * p;
}
// столбики: один ряд, тонкие, скруглённый верх, подсказка при наведении
function barChart(el, wrap, series) {
  const W = Math.max(320, el.clientWidth || 700), H = 260, P = { l: 52, r: 10, t: 14, b: 30 };
  const n = series.length;
  if (!n) { el.innerHTML = ""; return; }
  const max = Math.max(1, ...series.map((s) => s.views));
  const step = Math.max(1, niceStep(max / 4)), top = Math.ceil(max / step) * step;
  const iw = W - P.l - P.r, ih = H - P.t - P.b;
  const band = iw / n, bw = Math.max(3, Math.min(18, band - 4)), y0 = P.t + ih;
  const y = (v) => P.t + ih - (v / top) * ih;
  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Просмотры последних историй">`;
  for (let v = 0; v <= top; v += step) {
    svg += `<line x1="${P.l}" x2="${W - P.r}" y1="${y(v)}" y2="${y(v)}" stroke="var(--grid)" stroke-width="1"/>`;
    svg += `<text x="${P.l - 8}" y="${y(v) + 4}" text-anchor="end">${fmtNum(v)}</text>`;
  }
  const every = Math.ceil(n / Math.max(1, Math.floor(iw / 70)));
  series.forEach((s, i) => {
    const x = P.l + i * band + (band - bw) / 2, yt = y(s.views), h = y0 - yt, r = Math.min(4, h, bw / 2);
    const d = h <= 0 ? "" : `M${x},${y0} V${yt + r} Q${x},${yt} ${x + r},${yt} H${x + bw - r} Q${x + bw},${yt} ${x + bw},${yt + r} V${y0} Z`;
    svg += `<path class="bar-m" data-i="${i}" d="${d}"/>`;
    if (i % every === 0) svg += `<text x="${x + bw / 2}" y="${H - 10}" text-anchor="middle">${new Date(s.date * 1000).toLocaleDateString("ru-RU", { day: "numeric", month: "short" })}</text>`;
    svg += `<rect class="hit" data-i="${i}" x="${P.l + i * band}" y="${P.t}" width="${band}" height="${ih}" fill="transparent"/>`;
  });
  el.innerHTML = svg + "</svg>";
  const tip = $("#tip");
  $$(".hit", el).forEach((hEl) => {
    hEl.addEventListener("mousemove", (e) => {
      const s = series[hEl.dataset.i];
      wrap.classList.add("hovering");
      $$(".bar-m", el).forEach((b) => b.classList.toggle("hl", b.dataset.i === hEl.dataset.i));
      tip.innerHTML = `${fmtDate(s.date)}<br><b>${fmtNum(s.views)}</b> просмотров · <b>${fmtNum(s.reactions)}</b> реакций${s.caption ? `<br><span class="muted">${esc(s.caption.slice(0, 40))}</span>` : ""}`;
      tip.classList.remove("hidden");
      tip.style.left = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8) + "px";
      tip.style.top = e.clientY + 14 + "px";
    });
    hEl.addEventListener("mouseleave", () => { wrap.classList.remove("hovering"); tip.classList.add("hidden"); });
  });
}
onEnter.analytics = loadAnalytics;

// ================= НАСТРОЙКИ И TELEGRAM =================
async function refreshStatus() {
  try { S.status = await api("/api/status"); } catch { return; }
  S.settings = S.status.settings || {};
  const n = S.status.scheduled || 0, badge = $("#nav-sched");
  badge.textContent = n;
  badge.classList.toggle("hidden", !n);
  renderKpis();
}
async function loadSettings() {
  await refreshStatus();
  const s = S.settings;
  ["api_id", "api_hash", "cookies_browser", "auto_refresh_min", "watermark", "caption_custom", "caption_mode", "spread_min"].forEach((k) => {
    const el = $("#s-" + k);
    if (el && document.activeElement !== el) el.value = s[k] ?? "";
  });
  if (S.status.folders?.downloads) $("#s-path").textContent = "Файлы лежат тут: " + S.status.folders.downloads.replace(/[\\/][^\\/]+$/, "");
  apSync();
}
$("#s-save-api").onclick = (e) => guarded(e.currentTarget, async () => {
  const id = $("#s-api_id").value.trim(), hash = $("#s-api_hash").value.trim();
  if (!/^\d+$/.test(id)) throw new Error("api_id — это число, например 1234567");
  if (!/^[0-9a-f]{32}$/i.test(hash)) throw new Error("api_hash — это 32 символа из цифр и букв a–f");
  await api("/api/settings", { json: { api_id: id, api_hash: hash } });
  toast("Ключи сохранены. Теперь войди по номеру телефона.", "ok");
  await refreshTg();
  $("#tg-phone").focus();
});
$("#s-save-auto").onclick = (e) => guarded(e.currentTarget, async () => {
  S.settings = await api("/api/settings", { json: {
    watermark: $("#s-watermark").value.trim(), caption_custom: $("#s-caption_custom").value.trim(),
    caption_mode: $("#s-caption_mode").value, spread_min: Number($("#s-spread_min").value) || 0 } });
  toast("Сохранено", "ok");
  apSync(); syncControls(); preview();
});
$("#s-save-other").onclick = (e) => guarded(e.currentTarget, async () => {
  S.settings = await api("/api/settings", { json: { cookies_browser: $("#s-cookies_browser").value, auto_refresh_min: Number($("#s-auto_refresh_min").value) || 0 } });
  toast("Сохранено", "ok");
});
$("#tg-send").onclick = (e) => guarded(e.currentTarget, async () => {
  await api("/api/tg/send_code", { json: { phone: $("#tg-phone").value } });
  $("#tg-code-row").classList.remove("hidden");
  $("#tg-code").focus();
  toast("Код отправлен в Telegram — он придёт в чат «Telegram»", "ok");
});
$("#tg-signin").onclick = (e) => guarded(e.currentTarget, async () => {
  const r = await api("/api/tg/sign_in", { json: { code: $("#tg-code").value } });
  if (r.need_password) { $("#tg-pass-row").classList.remove("hidden"); $("#tg-pass").focus(); toast("Введи облачный пароль (двухэтапная защита)"); return; }
  toast("Вход выполнен! 🎉", "ok");
  refreshTg();
});
$("#tg-pass-go").onclick = (e) => guarded(e.currentTarget, async () => {
  await api("/api/tg/password", { json: { password: $("#tg-pass").value } });
  $("#tg-pass").value = "";
  toast("Вход выполнен! 🎉", "ok");
  refreshTg();
});
[["#tg-phone", "#tg-send"], ["#tg-code", "#tg-signin"], ["#tg-pass", "#tg-pass-go"]].forEach(([i, b]) => $(i).addEventListener("keydown", (e) => { if (e.key === "Enter") $(b).click(); }));

async function refreshTg() {
  let st;
  try { st = await api("/api/tg/status"); } catch (e) { st = { authorized: false, error: e.message }; }
  S.tg = st;
  const ava = $("#acc-ava");
  if (st.authorized) ava.textContent = initials(st.me.name); else ava.innerHTML = ico("user");
  $("#acc-name").textContent = st.authorized ? st.me.name : "Telegram";
  $("#acc-sub").textContent = st.authorized ? (st.me.username ? "@" + st.me.username : "подключён") : st.error ? "нет связи" : st.configured ? "нужно войти" : "не подключён";
  $("#acc-dot").className = "dot" + (st.authorized ? " on" : st.error ? " err" : "");
  $("#tg-me").classList.toggle("hidden", !st.authorized);
  $("#tg-setup").classList.toggle("hidden", !!st.authorized);
  $("#tg-login").classList.toggle("hidden", !st.configured || !!st.authorized);
  if (st.authorized) {
    $("#tg-me").innerHTML = `<div class="me-card"><span class="ava">${esc(initials(st.me.name))}</span><div style="flex:1;min-width:0"><b>${esc(st.me.name)}</b><small class="muted">${st.me.username ? "@" + esc(st.me.username) + " · " : ""}${st.me.premium ? "⭐ Premium" : "без Premium"}</small></div><span class="dot on"></span></div>
      <button class="btn danger sm" id="tg-logout">${ico("logout")}Выйти из Telegram</button>`;
    $("#tg-logout").onclick = () => guarded(null, async () => { if (!confirm("Выйти из Telegram в StoryBox?")) return; await api("/api/tg/logout", { json: {} }); refreshTg(); });
    loadPeers();
  } else if (st.error && st.error !== S.lastTgErr && S.page !== "settings") {
    toast(st.error, "err");
  }
  S.lastTgErr = st.error || null;
  renderTgCard(); renderKpis();
  if (S.page === "publish") pubUpdate();
  if (S.page === "stories" || S.page === "analytics") onEnter[S.page]();
}
async function loadPeers() {
  try { S.peers = await api("/api/tg/peers"); } catch { return; }
  $$(".peer-sel").forEach((sel) => {
    const cur = sel.id === "ap-peer" ? AP.peer : sel.value;
    sel.innerHTML = S.peers.map((p) => `<option value="${esc(p.id)}">${esc(p.title)}</option>`).join("");
    sel.value = S.peers.some((p) => p.id === cur) ? cur : "me";
  });
}

// ---- удобства ----
function syncPrefs() {
  $("#pref-catch").checked = $("#pref-catch2").checked = prefs.catch;
  $("#pref-notify").checked = prefs.notify;
  $("#pref-catch").closest(".switch-line").classList.toggle("hidden", !CLIP_OK);
  renderQueue();
}
async function setCatch(on) {
  if (on) {
    if (!CLIP_OK) { toast("Этот браузер не умеет читать буфер сам. Открой StoryBox в Chrome или Edge.", "err"); on = false; }
    else {
      try { const t = await navigator.clipboard.readText(); findUrls(t).forEach((u) => clipSeen.add(u)); toast("Готово! Скопируй ссылку и вернись в StoryBox — он сам предложит скачать.", "ok"); } catch { toast("Браузер не дал доступ к буферу. Разреши его в настройках сайта (значок замка в адресной строке).", "err"); on = false; }
    }
  }
  prefs.catch = on;
  LS.set("catch", on);
  syncPrefs();
}
$("#pref-catch").onchange = (e) => setCatch(e.target.checked);
$("#pref-catch2").onchange = (e) => setCatch(e.target.checked);
$("#pref-notify").onchange = async (e) => {
  let on = e.target.checked;
  if (on) {
    if (!("Notification" in window)) { toast("Браузер не умеет показывать уведомления", "err"); on = false; }
    else if ((await Notification.requestPermission()) !== "granted") { toast("Браузер не разрешил уведомления", "err"); on = false; }
  }
  prefs.notify = on;
  LS.set("notify", on);
  syncPrefs();
};
function renderJobsList() {
  const list = S.jobs.slice(0, 30);
  $("#jobs-list").innerHTML = list.length ? list.map((j) => `<div class="jl"><span>${esc(j.title)}${j.data?.title ? ` · <span class="muted">${esc(j.data.title.slice(0, 40))}</span>` : ""}</span>
    <span class="muted">${new Date(j.created * 1000).toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" })} ${j.status === "done" ? "✅" : j.status === "error" ? "❌" : j.progress >= 0 ? Math.round(j.progress) + "%" : "⏳"}</span>
    ${j.status === "error" ? `<span class="e">${esc(j.error)}</span>` : ""}</div>`).join("") : `<span class="muted">Пока пусто</span>`;
}
onEnter.settings = () => { loadSettings(); renderJobsList(); };

// ---- ловец ссылок из буфера ----
const clipSeen = new Set(JSON.parse(sessionStorage.getItem("sb.clip") || "[]"));
async function catchClipboard() {
  if (!prefs.catch || !CLIP_OK || document.hidden || !document.hasFocus()) return;
  let text;
  try { text = await navigator.clipboard.readText(); } catch { return; }
  const inBox = findUrls(linksEl.value);
  const urls = findUrls(text).filter((u) => !clipSeen.has(u) && !inBox.includes(u));
  if (!urls.length) return;
  urls.forEach((u) => clipSeen.add(u));
  sessionStorage.setItem("sb.clip", JSON.stringify([...clipSeen].slice(-80)));
  showCatch(urls.slice(0, 30));
}
function showCatch(urls) {
  const box = $("#catch"), s = siteOf(urls[0]);
  box.innerHTML = `<div class="ci">${ico("link")}</div>
    <div class="cb"><b>${urls.length > 1 ? `В буфере ${urls.length} ${plural(urls.length, "ссылка", "ссылки", "ссылок")}` : `Ссылка из буфера · ${esc(s.name)}`}</b><span>${esc(urls.map(shortUrl).join("  ·  "))}</span></div>
    <div class="ca"><button class="btn sm primary" data-c="dl">${ico("download")}Скачать</button><button class="btn sm magic" data-c="auto" title="Скачать и выложить в историю с настройками из Студии">${ico("zap")}В историю</button><button class="icon-btn" data-c="x" title="Не надо">${ico("x")}</button></div>`;
  box.classList.remove("hidden");
  clearTimeout(box._t);
  box._t = setTimeout(() => box.classList.add("hidden"), 25000);
  box.onclick = (e) => {
    const c = e.target.closest("[data-c]")?.dataset.c;
    if (!c) return;
    box.classList.add("hidden");
    if (c === "dl") startDownload(urls, false).then(() => go("studio")).catch((er) => toast(er.message, "err"));
    if (c === "auto") startAutopilot(urls).then((j) => j && go("studio")).catch((er) => toast(er.message, "err"));
  };
}
window.addEventListener("focus", () => setTimeout(catchClipboard, 200));
document.addEventListener("visibilitychange", () => { if (!document.hidden) setTimeout(catchClipboard, 300); });

// ================= общее: клики, вставка, перетаскивание, клавиши =================
function openModal(html) { $("#modal-body").innerHTML = html; $("#modal").classList.remove("hidden"); }
function closeModal() { $("#modal").classList.add("hidden"); $("#modal-body").innerHTML = ""; }
$("#modal-x").onclick = closeModal;
$("#modal").onclick = (e) => { if (e.target.id === "modal") closeModal(); };

document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-edit],[data-pub],[data-folder],[data-hide],[data-retry],[data-apretry],[data-promo-catch]");
  if (!t) return;
  if (t.dataset.edit !== undefined) { closeModal(); openEditor(t.dataset.edit); }
  else if (t.dataset.pub !== undefined) { closeModal(); openPublish(t.dataset.pub); }
  else if (t.dataset.folder !== undefined) api("/api/open_folder", { json: { folder: t.dataset.folder } }).catch((er) => toast(er.message, "err"));
  else if (t.dataset.hide !== undefined) hideJobs([t.dataset.hide]);
  else if (t.dataset.retry !== undefined) guarded(t, async () => { await startDownload([t.dataset.retry], t.dataset.audio === "1"); hideJobs([t.dataset.job]); });
  else if (t.dataset.apretry !== undefined) guarded(t, () => startAutopilot(JSON.parse(t.dataset.apretry)));
  else if (t.dataset.promoCatch !== undefined) setCatch(true);
});

document.addEventListener("paste", (e) => {
  const inField = e.target.closest?.("input, textarea, select, [contenteditable]");
  const files = [...(e.clipboardData?.files || [])];
  if (files.length && !inField) {
    e.preventDefault();
    uploadFiles(files).then((f) => { const first = f.find((p) => kindOf(p) !== "audio"); if (first) openEditor(first); }).catch((er) => toast(er.message, "err"));
    return;
  }
  if (inField) return;
  const urls = findUrls(e.clipboardData?.getData("text") || "");
  if (!urls.length) return;
  e.preventDefault();
  urls.forEach((u) => clipSeen.add(u));
  go("studio");
  addLinks(urls);
  linksEl.focus();
  toast(urls.length > 1 ? `Добавил ${urls.length} ${plural(urls.length, "ссылку", "ссылки", "ссылок")}` : "Ссылка добавлена — жми «Скачать» или «В историю»", "ok");
});

let dragDepth = 0;
const hasFiles = (e) => [...(e.dataTransfer?.types || [])].includes("Files");
window.addEventListener("dragenter", (e) => { if (!hasFiles(e)) return; dragDepth++; $("#drop").classList.remove("hidden"); });
window.addEventListener("dragleave", (e) => { if (!hasFiles(e)) return; if (--dragDepth <= 0) { dragDepth = 0; $("#drop").classList.add("hidden"); } });
window.addEventListener("dragover", (e) => { e.preventDefault(); });
window.addEventListener("drop", (e) => {
  e.preventDefault();
  dragDepth = 0;
  $("#drop").classList.add("hidden");
  const files = e.dataTransfer?.files;
  if (files?.length) {
    uploadFiles(files).then((f) => {
      const first = f.find((p) => kindOf(p) !== "audio");
      if (first && S.page === "publish") { PUB.path = first; renderPubStrip(); pubUpdate(); } else if (first) openEditor(first);
      else toast("Загружено", "ok");
    }).catch((er) => toast(er.message, "err"));
    return;
  }
  const urls = findUrls(e.dataTransfer?.getData("text/uri-list") || e.dataTransfer?.getData("text") || "");
  if (urls.length) { go("studio"); addLinks(urls); }
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { closeModal(); $("#catch").classList.add("hidden"); return; }
  if (e.target.closest?.("input, textarea, select, [contenteditable]") || e.ctrlKey || e.metaKey || e.altKey) return;
  if (/^[1-7]$/.test(e.key)) { e.preventDefault(); go(PAGES[Number(e.key) - 1]); return; }
  if (S.page === "editor" && ED.item?.kind === "video") {
    if (e.code === "Space") { e.preventDefault(); togglePlay(); }
    else if (e.code === "KeyI") $("#set-start").click();
    else if (e.code === "KeyO") $("#set-end").click();
    else if (e.code === "ArrowLeft" || e.code === "ArrowRight") {
      e.preventDefault();
      const v = ED.el;
      v.currentTime = Math.max(0, Math.min(ED.dur, v.currentTime + (e.code === "ArrowLeft" ? -1 : 1) * (e.shiftKey ? 0.1 : 1)));
      drawHead();
    }
  }
});

// ================= старт =================
(async function init() {
  route();
  syncPrefs();
  apSync();
  autoGrow();
  jobLoop();
  await loadSettings().catch(() => {});
  loadLibrary(true);
  await refreshTg();
  loadBest();
  setInterval(refreshStatus, 15000);
  setInterval(() => { if (S.page === "planner" && !document.hidden) loadPlanner(); }, 6000);
  setInterval(refreshTg, 5 * 60000);
  if (prefs.catch) setTimeout(catchClipboard, 800);
})();
