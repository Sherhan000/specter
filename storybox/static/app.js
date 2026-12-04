"use strict";
// ---------- помощники ----------
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const mediaUrl = (rel, dl) => "/media/" + rel.split("/").map(encodeURIComponent).join("/") + (dl ? "?dl=1" : "");
const thumbUrl = (rel) => "/api/thumb?path=" + encodeURIComponent(rel);
const fmtNum = (n) => (n == null ? "—" : Number(n).toLocaleString("ru-RU"));
const fmtSize = (b) => (b > 1e9 ? (b / 1e9).toFixed(1) + " ГБ" : b > 1e6 ? (b / 1e6).toFixed(1) + " МБ" : Math.max(1, Math.round(b / 1e3)) + " КБ");
const fmtDur = (s) => { if (!s) return ""; s = Math.round(s); const m = Math.floor(s / 60); return `${m}:${String(s % 60).padStart(2, "0")}`; };
const fmtDate = (ts) => new Date(ts * 1000).toLocaleString("ru-RU", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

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
  const r = await fetch(path, o);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || `Ошибка ${r.status}`);
  return data;
}

function toast(msg, type = "") {
  const t = document.createElement("div");
  t.className = "toast " + type;
  t.textContent = msg;
  $("#toasts").append(t);
  setTimeout(() => t.remove(), type === "err" ? 8000 : 4000);
}

// прогресс фоновой задачи
async function runJob(jobId, box) {
  box.innerHTML = `<div class="prog"><div class="prog-bar"><div></div></div><div class="prog-text">Начинаю...</div></div>`;
  const bar = $(".prog-bar > div", box), text = $(".prog-text", box);
  for (;;) {
    await sleep(500);
    const j = await api("/api/jobs/" + jobId);
    bar.style.width = j.progress + "%";
    text.textContent = `${j.message} ${j.status === "running" ? Math.round(j.progress) + "%" : ""}`;
    if (j.status === "done") { setTimeout(() => (box.innerHTML = ""), 800); return j.result; }
    if (j.status === "error") { $(".prog", box).classList.add("err"); text.textContent = j.error; throw new Error(j.error); }
  }
}

async function guarded(btn, fn) {
  if (btn) btn.disabled = true;
  try { return await fn(); }
  catch (e) { toast(e.message, "err"); }
  finally { if (btn) btn.disabled = false; }
}

// ---------- вкладки ----------
function showTab(name) {
  $$(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === name));
  $$(".page").forEach((p) => p.classList.toggle("active", p.id === "tab-" + name));
  if (name === "editor") loadLibrary();
  if (name === "publish") fillPublishFiles();
  if (name === "settings") loadJobs();
  if (name === "analytics") loadAnalytics(false);
}
$$(".tab").forEach((t) => t.addEventListener("click", () => showTab(t.dataset.tab)));
document.addEventListener("click", (e) => {
  const g = e.target.closest("[data-goto]");
  if (g) { e.preventDefault(); showTab(g.dataset.goto); }
});

// карточка файла с кнопками
function fileActions(rel) {
  const kind = /\.(mp3|m4a|wav|ogg|aac|opus|flac)$/i.test(rel) ? "audio" : "media";
  return `<div class="actions">
    ${kind === "media" ? `<button class="small" data-edit="${esc(rel)}">✂️ Монтаж</button><button class="small" data-pub="${esc(rel)}">📤 В историю</button>` : ""}
    <a class="btn small" href="${mediaUrl(rel, true)}">💾 Сохранить на компьютер</a>
  </div>`;
}
document.addEventListener("click", (e) => {
  const ed = e.target.closest("[data-edit]");
  if (ed) { showTab("editor"); openInEditor(ed.dataset.edit); }
  const pb = e.target.closest("[data-pub]");
  if (pb) { state.publishFile = pb.dataset.pub; showTab("publish"); }
  const fo = e.target.closest("[data-folder]");
  if (fo) api("/api/open_folder", { json: { folder: fo.dataset.folder } }).catch((er) => toast(er.message, "err"));
});

const state = { library: [], current: null, concat: [], publishFile: null, tg: null, stories: [], selected: new Set() };

// ---------- СКАЧАТЬ ----------
$("#dl-paste").onclick = async () => {
  try { $("#dl-url").value = (await navigator.clipboard.readText()).trim(); }
  catch { toast("Не получилось прочитать буфер. Вставь ссылку вручную (Ctrl+V).", "err"); }
};
$("#dl-url").addEventListener("keydown", (e) => { if (e.key === "Enter") $("#dl-video").click(); });

function infoCard(i) {
  return `<div class="card panel">
    ${i.thumbnail ? `<img src="${esc(i.thumbnail)}" referrerpolicy="no-referrer" onerror="this.remove()">` : ""}
    <div class="info">
      <div class="title">${esc(i.title || "Без названия")}</div>
      <div class="muted small">${esc(i.uploader)} · ${esc(i.site)}${i.items > 1 ? ` · ${i.items} файлов` : ""}</div>
      <div class="stats">
        ${i.views != null ? `<span>👁 ${fmtNum(i.views)}</span>` : ""}
        ${i.likes != null ? `<span>❤️ ${fmtNum(i.likes)}</span>` : ""}
        ${i.comments != null ? `<span>💬 ${fmtNum(i.comments)}</span>` : ""}
        ${i.duration ? `<span>⏱ ${fmtDur(i.duration)}</span>` : ""}
      </div>
    </div></div>`;
}

$("#dl-info").onclick = (e) => guarded(e.currentTarget, async () => {
  $("#dl-card").innerHTML = `<div class="muted">Смотрю...</div>`;
  try { $("#dl-card").innerHTML = infoCard(await api("/api/download/info", { json: { url: $("#dl-url").value } })); }
  catch (er) { $("#dl-card").innerHTML = ""; throw er; }
});

async function startDownload(btn, audio) {
  await guarded(btn, async () => {
    $("#dl-result").innerHTML = "";
    const { job } = await api("/api/download", { json: { url: $("#dl-url").value, audio } });
    const res = await runJob(job, $("#dl-progress"));
    $("#dl-card").innerHTML = infoCard(res.info);
    $("#dl-result").innerHTML = res.files.map((f) => `
      <div class="card panel">
        ${/\.(mp3|m4a)$/i.test(f) ? `<div style="font-size:40px;width:96px;text-align:center">🎵</div>` : `<img src="${thumbUrl(f)}" onerror="this.remove()">`}
        <div class="info"><div class="title">${esc(f.split("/").pop())}</div>${fileActions(f)}</div>
      </div>`).join("") + `<button class="small" data-folder="downloads">📂 Открыть папку</button>`;
    toast("Скачано!", "ok");
  });
}
$("#dl-video").onclick = (e) => startDownload(e.currentTarget, false);
$("#dl-audio").onclick = (e) => startDownload(e.currentTarget, true);

// ---------- БИБЛИОТЕКА ----------
async function loadLibrary() {
  try { state.library = await api("/api/library"); } catch (e) { toast(e.message, "err"); return; }
  renderLibrary();
  fillMusic();
}
function renderLibrary() {
  const f = $("#lib-filter").value;
  const items = state.library.filter((i) => !f || i.folder === f);
  if (!items.length) { $("#lib-list").innerHTML = `<div class="empty small">Здесь пока пусто</div>`; return; }
  $("#lib-list").innerHTML = items.map((i) => {
    const ord = state.concat.indexOf(i.path);
    const th = i.kind === "audio" ? `<div class="th">🎵</div>` : `<div class="th" style="background-image:url('${thumbUrl(i.path)}')"></div>`;
    const meta = [i.kind === "image" ? "фото" : fmtDur(i.duration), i.width ? `${i.width}×${i.height}` : "", fmtSize(i.size)].filter(Boolean).join(" · ");
    return `<div class="lib-item ${state.current?.path === i.path || ord >= 0 ? "sel" : ""}" data-path="${esc(i.path)}">
      ${ord >= 0 ? `<span class="ord">${ord + 1}</span>` : ""}${th}
      <div style="min-width:0"><div class="nm" title="${esc(i.name)}">${esc(i.name)}</div><div class="mt">${meta}</div></div></div>`;
  }).join("");
}
$("#lib-filter").onchange = renderLibrary;
$("#lib-open").onclick = () => api("/api/open_folder", { json: { folder: $("#lib-filter").value || "edits" } });
$("#lib-list").onclick = (e) => {
  const it = e.target.closest(".lib-item");
  if (!it) return;
  const path = it.dataset.path;
  if (!$("#concat-box").classList.contains("hidden")) {
    const item = state.library.find((x) => x.path === path);
    if (item?.kind === "audio") return toast("Аудио нельзя склеивать с видео. Добавь его как музыку.", "err");
    const k = state.concat.indexOf(path);
    k >= 0 ? state.concat.splice(k, 1) : state.concat.push(path);
    $("#concat-count").textContent = state.concat.length;
    renderLibrary();
  } else openInEditor(path);
};
$("#lib-concat-toggle").onclick = () => {
  const box = $("#concat-box");
  box.classList.toggle("hidden");
  state.concat = [];
  $("#concat-count").textContent = 0;
  $("#lib-concat-toggle").textContent = box.classList.contains("hidden") ? "Склеить несколько" : "Отмена склейки";
  renderLibrary();
};
$("#concat-go").onclick = (e) => guarded(e.currentTarget, async () => {
  if (state.concat.length < 2) throw new Error("Выбери хотя бы 2 файла");
  const { job } = await api("/api/concat", { json: { paths: state.concat, aspect: $("#concat-aspect").value, fit: $("#concat-fit").value, story_ready: $("#concat-story").checked } });
  if (!state.current) { $("#ed-empty").classList.add("hidden"); $("#ed-body").classList.remove("hidden"); }
  const res = await runJob(job, $("#ed-progress"));
  $("#lib-concat-toggle").click();
  await loadLibrary();
  showResult(res);
});

async function uploadFiles(input, then) {
  const fd = new FormData();
  [...input.files].forEach((f) => fd.append("files", f));
  if (![...fd.keys()].length) return;
  toast("Загружаю файл...");
  try {
    const { files } = await api("/api/upload", { form: fd });
    await loadLibrary();
    then?.(files);
  } catch (e) { toast(e.message, "err"); }
  input.value = "";
}
$("#lib-upload").onchange = (e) => uploadFiles(e.target, (f) => f[0] && openInEditor(f[0]));
$("#music-upload").onchange = (e) => uploadFiles(e.target, (f) => { if (f[0]) $("#o-music").value = f[0]; });

function fillMusic() {
  const sel = $("#o-music"), cur = sel.value;
  const audio = state.library.filter((i) => i.kind === "audio" || (i.kind === "video" && i.has_audio && i.path !== state.current?.path));
  sel.innerHTML = `<option value="">Нет</option>` +
    audio.map((i) => `<option value="${esc(i.path)}">${i.kind === "audio" ? "🎵" : "🎬"} ${esc(i.name)}</option>`).join("");
  sel.value = cur;
}

// ---------- МОНТАЖ ----------
const OPS = ["start", "end", "aspect", "fit", "rotate", "hflip", "vflip", "brightness", "contrast", "saturation", "speed",
  "fade_in", "fade_out", "image_duration", "volume", "mute", "music", "music_volume", "keep_original", "text", "text_pos",
  "text_color", "text_size", "text_bg", "format", "quality", "story_ready"];
const DEFAULTS = {};
OPS.forEach((k) => { const el = $("#o-" + k); DEFAULTS[k] = el.type === "checkbox" ? el.checked : el.value; });

function getOps() {
  const o = {};
  OPS.forEach((k) => {
    const el = $("#o-" + k);
    o[k] = el.type === "checkbox" ? el.checked : el.type === "number" || el.type === "range" ? (el.value === "" ? null : Number(el.value)) : el.value;
  });
  return o;
}
function setOps(o) {
  Object.entries(o).forEach(([k, v]) => { const el = $("#o-" + k); if (!el) return; el.type === "checkbox" ? (el.checked = !!v) : (el.value = v ?? ""); });
  livePreview();
}

function openInEditor(path) {
  const item = state.library.find((i) => i.path === path);
  if (!item) { loadLibrary().then(() => state.library.find((i) => i.path === path) && openInEditor(path)); return; }
  if (item.kind === "audio") return toast("Это аудио. Выбери его как музыку для видео.", "err");
  state.current = item;
  $("#ed-empty").classList.add("hidden");
  $("#ed-body").classList.remove("hidden");
  $("#ed-result").innerHTML = "";
  $("#ed-name").textContent = item.name;
  $("#ed-meta").textContent = [item.kind === "image" ? "Фото" : "Видео " + fmtDur(item.duration), `${item.width}×${item.height}`, fmtSize(item.size), item.kind === "video" && !item.has_audio ? "без звука" : ""].filter(Boolean).join(" · ");
  $("#ed-media").innerHTML = item.kind === "image"
    ? `<img id="ed-el" src="${mediaUrl(item.path)}">`
    : `<video id="ed-el" src="${mediaUrl(item.path)}" controls playsinline preload="metadata"></video>`;
  $$(".video-only").forEach((el) => el.classList.toggle("hidden", item.kind !== "video"));
  $$(".image-only").forEach((el) => el.classList.toggle("hidden", item.kind !== "image"));
  setOps({ ...DEFAULTS, start: 0, end: item.kind === "video" ? item.duration.toFixed(1) : "", format: item.kind === "image" ? "jpg" : "mp4" });
  $("#qa-save").href = mediaUrl(item.path, true);
  renderLibrary();
  fillMusic();
}

function livePreview() {
  const o = getOps(), el = $("#ed-el");
  ["brightness", "contrast", "saturation", "text_size"].forEach((k) => ($("#v-" + k).textContent = o[k]));
  ["volume", "music_volume"].forEach((k) => ($("#v-" + k).textContent = Math.round(o[k] * 100) + "%"));
  if (state.current?.kind === "video") {
    const len = Math.max(0, (o.end ?? state.current.duration) - (o.start || 0)) / (o.speed || 1);
    $("#trim-len").textContent = `Длина результата: ${len.toFixed(1)} с` + (o.story_ready && len > 60 ? " (для сторис обрежется до 60 с)" : "");
  }
  if (!el) return;
  el.style.filter = `brightness(${1 + o.brightness}) contrast(${o.contrast}) saturate(${o.saturation})`;
  el.style.transform = `rotate(${o.rotate}deg) scale(${o.hflip ? -1 : 1}, ${o.vflip ? -1 : 1})`;
  if (el.tagName === "VIDEO") { el.playbackRate = o.speed; el.muted = o.mute; el.volume = Math.min(1, o.volume); }
}
$$("#ed-body input, #ed-body select, #ed-body textarea").forEach((el) => el.addEventListener("input", livePreview));

$("#set-start").onclick = () => { const v = $("#ed-el"); if (v?.currentTime != null) { $("#o-start").value = v.currentTime.toFixed(1); livePreview(); } };
$("#set-end").onclick = () => { const v = $("#ed-el"); if (v?.currentTime != null) { $("#o-end").value = v.currentTime.toFixed(1); livePreview(); } };
// не играть за пределами обрезки
document.addEventListener("timeupdate", (e) => {
  if (e.target.id !== "ed-el") return;
  const end = Number($("#o-end").value), start = Number($("#o-start").value) || 0;
  if (end && e.target.currentTime > end) { e.target.pause(); e.target.currentTime = start; }
}, true);

$("#pr-story").onclick = () => setOps({ aspect: "9:16", fit: "blur", story_ready: true, format: state.current?.kind === "image" ? "jpg" : "mp4" });
$("#pr-square").onclick = () => setOps({ aspect: "1:1", fit: "crop", story_ready: false });
$("#pr-reset").onclick = () => state.current && openInEditor(state.current.path);
$("#qa-mp3").onclick = (e) => guarded(e.currentTarget, async () => {
  const { job } = await api("/api/extract_audio", { json: { path: state.current.path } });
  showResult(await runJob(job, $("#ed-progress")));
});
$("#qa-frame").onclick = (e) => guarded(e.currentTarget, async () => {
  const v = $("#ed-el");
  const ops = { ...getOps(), format: "jpg", story_ready: false, start: v?.currentTime || 0 };
  const { job } = await api("/api/edit", { json: { path: state.current.path, ops } });
  showResult(await runJob(job, $("#ed-progress")));
});
$("#qa-publish").onclick = () => { state.publishFile = state.current.path; showTab("publish"); };
$("#qa-delete").onclick = async () => {
  if (!confirm(`Удалить файл «${state.current.name}» с компьютера?`)) return;
  await api("/api/library/delete", { json: { path: state.current.path } });
  state.current = null;
  $("#ed-body").classList.add("hidden");
  $("#ed-empty").classList.remove("hidden");
  loadLibrary();
};

$("#ed-go").onclick = (e) => guarded(e.currentTarget, async () => {
  $("#ed-result").innerHTML = "";
  const { job } = await api("/api/edit", { json: { path: state.current.path, ops: getOps() } });
  showResult(await runJob(job, $("#ed-progress")));
});

async function showResult(res) {
  await loadLibrary();
  $("#ed-result").innerHTML = `<div class="card panel">
    ${/\.(mp3)$/i.test(res.path) ? `<div style="font-size:40px;width:96px;text-align:center">🎵</div>` : `<img src="${thumbUrl(res.path)}" onerror="this.remove()">`}
    <div class="info"><div class="title">Готово: ${esc(res.name)}</div>${fileActions(res.path)}</div></div>`;
  toast("Готово!", "ok");
}

// ---------- TELEGRAM: статус и вход ----------
async function refreshTg() {
  let st;
  try { st = await api("/api/tg/status"); } catch (e) { st = { authorized: false, error: e.message }; }
  state.tg = st;
  const badge = $("#tg-badge");
  badge.textContent = st.authorized ? `Telegram: ${st.me.name}` : "Telegram: не подключён";
  badge.classList.toggle("ok", !!st.authorized);
  $$(".need-tg").forEach((b) => b.classList.toggle("hidden", !!st.authorized));
  $("#tg-me").classList.toggle("hidden", !st.authorized);
  $("#tg-setup").classList.toggle("hidden", !!st.authorized);
  $("#tg-login").classList.toggle("hidden", !st.configured || !!st.authorized);
  if (st.authorized) {
    $("#tg-me").innerHTML = `<p>✅ Вошёл как <b>${esc(st.me.name)}</b> ${st.me.username ? "@" + esc(st.me.username) : ""} ${st.me.premium ? "· ⭐ Premium" : ""}</p>
      <button id="tg-logout" class="danger small">Выйти из Telegram</button>`;
    $("#tg-logout").onclick = async () => { if (confirm("Выйти из Telegram в StoryBox?")) { await api("/api/tg/logout", { json: {} }); refreshTg(); } };
    loadPeers();
  } else if (st.error) {
    toast(st.error, "err");
  }
}

async function loadSettings() {
  const { settings } = await api("/api/status");
  ["api_id", "api_hash", "cookies_browser", "auto_refresh_min"].forEach((k) => ($("#s-" + k).value = settings[k] ?? ""));
}
$("#s-save-api").onclick = (e) => guarded(e.currentTarget, async () => {
  await api("/api/settings", { json: { api_id: $("#s-api_id").value.trim(), api_hash: $("#s-api_hash").value.trim() } });
  toast("Сохранено. Теперь войди по номеру телефона.", "ok");
  refreshTg();
});
$("#s-save-other").onclick = (e) => guarded(e.currentTarget, async () => {
  await api("/api/settings", { json: { cookies_browser: $("#s-cookies_browser").value, auto_refresh_min: Number($("#s-auto_refresh_min").value) || 0 } });
  toast("Сохранено", "ok");
});
$("#tg-send").onclick = (e) => guarded(e.currentTarget, async () => {
  await api("/api/tg/send_code", { json: { phone: $("#tg-phone").value } });
  $("#tg-code-row").classList.remove("hidden");
  $("#tg-code").focus();
  toast("Код отправлен в Telegram", "ok");
});
$("#tg-signin").onclick = (e) => guarded(e.currentTarget, async () => {
  const r = await api("/api/tg/sign_in", { json: { code: $("#tg-code").value } });
  if (r.need_password) { $("#tg-pass-row").classList.remove("hidden"); $("#tg-pass").focus(); toast("Введи облачный пароль (двухэтапная защита)"); return; }
  toast("Вход выполнен!", "ok");
  refreshTg();
});
$("#tg-pass-go").onclick = (e) => guarded(e.currentTarget, async () => {
  await api("/api/tg/password", { json: { password: $("#tg-pass").value } });
  $("#tg-pass").value = "";
  toast("Вход выполнен!", "ok");
  refreshTg();
});

async function loadPeers() {
  try {
    const peers = await api("/api/tg/peers");
    ["#pub-peer", "#st-peer", "#an-peer"].forEach((s) => {
      const sel = $(s), cur = sel.value;
      sel.innerHTML = peers.map((p) => `<option value="${esc(p.id)}">${esc(p.title)}</option>`).join("");
      sel.value = peers.some((p) => p.id === cur) ? cur : "me";
    });
  } catch { /* не страшно */ }
}

async function loadJobs() {
  const list = await api("/api/jobs").catch(() => []);
  $("#jobs-list").innerHTML = list.length ? `<table>${list.map((j) => `<tr><td>${esc(j.title)}</td><td>${new Date(j.created * 1000).toLocaleTimeString("ru-RU")}</td>
    <td>${j.status === "done" ? "✅" : j.status === "error" ? "❌ " + esc(j.error) : Math.round(j.progress) + "%"}</td></tr>`).join("")}</table>` : "Пока пусто";
}

// ---------- ОПУБЛИКОВАТЬ ----------
async function fillPublishFiles() {
  await loadLibrary();
  const sel = $("#pub-file");
  const items = state.library.filter((i) => i.kind !== "audio");
  sel.innerHTML = items.length ? items.map((i) => `<option value="${esc(i.path)}">${i.kind === "image" ? "🖼" : "🎬"} ${esc(i.name)}</option>`).join("") : `<option value="">Нет файлов</option>`;
  if (state.publishFile && items.some((i) => i.path === state.publishFile)) sel.value = state.publishFile;
  state.publishFile = null;
  pubPreview();
}
function pubPreview() {
  const item = state.library.find((i) => i.path === $("#pub-file").value);
  const box = $("#pub-media");
  if (!item) { box.className = "empty small"; box.textContent = "Нет файла"; return; }
  box.className = "";
  box.innerHTML = item.kind === "image" ? `<img src="${mediaUrl(item.path)}">` : `<video src="${mediaUrl(item.path)}" controls playsinline preload="metadata"></video>`;
}
$("#pub-file").onchange = pubPreview;
$("#pub-upload").onchange = (e) => uploadFiles(e.target, (f) => { state.publishFile = f[0]; fillPublishFiles(); });
$("#pub-go").onclick = (e) => guarded(e.currentTarget, async () => {
  if (!state.tg?.authorized) throw new Error("Сначала войди в Telegram в Настройках");
  if (!$("#pub-file").value) throw new Error("Выбери файл");
  const period = Number($("#pub-period").value);
  if (period !== 24 && !state.tg.me.premium) throw new Error("Срок кроме 24 часов доступен только с Telegram Premium");
  const { job } = await api("/api/tg/publish", { json: {
    path: $("#pub-file").value, peer: $("#pub-peer").value, caption: $("#pub-caption").value,
    privacy: $("#pub-privacy").value, period, pinned: $("#pub-pinned").checked,
    noforwards: $("#pub-noforwards").checked, prepare: $("#pub-prepare").checked, fit: $("#pub-fit").value } });
  await runJob(job, $("#pub-progress"));
  toast("История опубликована! 🎉", "ok");
  $("#pub-caption").value = "";
});

// ---------- МОИ ИСТОРИИ ----------
const storyThumb = (peer, id) => `/api/tg/thumb?peer=${encodeURIComponent(peer)}&id=${id}`;
$("#st-load").onclick = (e) => guarded(e.currentTarget, async () => {
  const peer = $("#st-peer").value;
  $("#st-grid").innerHTML = `<div class="empty">Загружаю истории...</div>`;
  try { state.stories = await api("/api/tg/stories?peer=" + encodeURIComponent(peer)); }
  catch (er) { $("#st-grid").innerHTML = ""; throw er; }
  state.selected.clear();
  renderStories();
});
function renderStories() {
  const peer = $("#st-peer").value;
  const list = state.stories;
  const active = list.filter((s) => s.active).length;
  $("#st-count").textContent = list.length ? `Всего ${list.length}, активных ${active}` : "";
  if (!list.length) { $("#st-grid").innerHTML = `<div class="empty">Историй нет</div>`; return; }
  $("#st-grid").innerHTML = list.map((s) => `
    <div class="st ${state.selected.has(s.id) ? "sel" : ""}" data-id="${s.id}">
      <div class="img" style="background-image:url('${storyThumb(peer, s.id)}')">
        <input type="checkbox" class="chk" ${state.selected.has(s.id) ? "checked" : ""}>
        <span class="badge ${s.active ? "on" : ""}">${s.active ? "Активна" : s.pinned ? "В профиле" : "Архив"}</span>
        <span class="kind">${s.kind === "video" ? "🎬" : "🖼"}</span>
      </div>
      <div class="meta"><div class="d">${fmtDate(s.date)}</div>
        <div>👁 ${fmtNum(s.views)} &nbsp; ❤️ ${fmtNum(s.reactions_count)}</div>
        ${s.caption ? `<div class="cap">${esc(s.caption)}</div>` : ""}</div>
    </div>`).join("");
}
$("#st-grid").onclick = (e) => {
  const card = e.target.closest(".st");
  if (!card) return;
  const id = Number(card.dataset.id);
  if (e.target.classList.contains("chk")) {
    e.target.checked ? state.selected.add(id) : state.selected.delete(id);
    card.classList.toggle("sel", e.target.checked);
    return;
  }
  openStory(state.stories.find((s) => s.id === id));
};
$("#st-all").onclick = () => {
  const all = state.selected.size < state.stories.length;
  state.selected = new Set(all ? state.stories.map((s) => s.id) : []);
  renderStories();
};
$("#st-open").onclick = () => api("/api/open_folder", { json: { folder: "stories" } });
async function downloadStories(ids, btn) {
  return guarded(btn, async () => {
    if (!ids.length) throw new Error("Отметь истории галочкой или нажми «Выбрать все»");
    const { job } = await api("/api/tg/download", { json: { peer: $("#st-peer").value, ids } });
    const res = await runJob(job, $("#st-progress"));
    toast(`Скачано: ${res.files.length}. Они в папке «Истории» и во вкладке «Монтаж».`, "ok");
    return res;
  });
}
$("#st-dl").onclick = (e) => downloadStories([...state.selected], e.currentTarget);

const PRIVACY = { all: "Все", contacts: "Контакты", close: "Близкие друзья", selected: "Выбранные люди" };
async function openStory(s) {
  const peer = $("#st-peer").value;
  $("#modal-body").innerHTML = `<div class="story-view">
    <div class="media"><img src="${storyThumb(peer, s.id)}"></div>
    <div class="side">
      <h2>История от ${fmtDate(s.date)}</h2>
      <div class="muted small">${s.active ? "Активна до " + fmtDate(s.expire) : "Истекла"} · ${s.kind === "video" ? "Видео" : "Фото"} · Видят: ${PRIVACY[s.privacy] || s.privacy}</div>
      ${s.caption ? `<p>${esc(s.caption)}</p>` : ""}
      <div class="stats"><span>👁 ${fmtNum(s.views)} просмотров</span><span>❤️ ${fmtNum(s.reactions_count)} реакций</span><span>↪️ ${fmtNum(s.forwards)} пересылок</span></div>
      ${s.reactions.length ? `<div class="emoji-row" style="margin-top:8px">${s.reactions.map((r) => `<span>${esc(r.emoji)} ${r.count}</span>`).join("")}</div>` : ""}
      <div class="actions"><button class="primary small" id="m-dl">⬇️ Скачать</button><span id="m-files"></span></div>
      <h2 style="margin-top:16px">Кто смотрел</h2>
      <div id="m-viewers" class="viewers muted">Загружаю...</div>
    </div></div>`;
  $("#modal").classList.remove("hidden");
  $("#m-dl").onclick = async (e) => {
    const res = await downloadStories([s.id], e.currentTarget);
    if (res) $("#m-files").innerHTML = res.files.map((f) => fileActions(f)).join("");
  };
  try {
    const r = await api(`/api/tg/viewers?peer=${encodeURIComponent(peer)}&id=${s.id}`);
    $("#m-viewers").classList.remove("muted");
    $("#m-viewers").innerHTML = (r.note ? `<p class="muted small">${esc(r.note)}</p>` : "") + (r.viewers.length
      ? `<table><tr><th>Кто</th><th>Реакция</th><th>Когда</th></tr>${r.viewers.map((v) => `<tr><td>${esc(v.name)} ${v.username ? `<span class="muted">@${esc(v.username)}</span>` : ""}</td><td>${esc(v.reaction)}</td><td class="muted">${v.date ? fmtDate(v.date) : ""}</td></tr>`).join("")}</table>`
      : `<p class="muted">Список зрителей недоступен. Telegram показывает его только 24 часа после истечения истории (с Premium — дольше).</p>`);
  } catch (e) { $("#m-viewers").textContent = e.message; }
}
$("#modal-x").onclick = () => $("#modal").classList.add("hidden");
$("#modal").onclick = (e) => { if (e.target.id === "modal") $("#modal").classList.add("hidden"); };
document.addEventListener("keydown", (e) => { if (e.key === "Escape") $("#modal").classList.add("hidden"); });

// ---------- АНАЛИТИКА ----------
$("#an-refresh").onclick = (e) => guarded(e.currentTarget, async () => {
  const { job } = await api("/api/tg/refresh", { json: { peer: $("#an-peer").value } });
  renderAnalytics(await runJob(job, $("#an-progress")));
  toast("Статистика обновлена", "ok");
});
$("#an-peer").onchange = () => loadAnalytics(true);
async function loadAnalytics(force) {
  if (!force && $("#an-body").dataset.loaded) return;
  try { renderAnalytics(await api("/api/tg/analytics?peer=" + encodeURIComponent($("#an-peer").value))); } catch { /* ещё нет данных */ }
}

function renderAnalytics(a) {
  const body = $("#an-body");
  body.dataset.loaded = "1";
  if (!a.totals.stories) { body.innerHTML = `<div class="empty">Данных пока нет. Нажми «Обновить данные».</div>`; return; }
  const t = a.totals;
  const tile = (v, l) => `<div class="tile"><div class="v">${v}</div><div class="l">${l}</div></div>`;
  const best = a.best_hours.length ? `Лучше всего заходят истории, выложенные в <b>${a.best_hours.map((h) => `${String(h.hour).padStart(2, "0")}:00`).join(", ")}</b> (в среднем ${fmtNum(a.best_hours[0].avg)} просмотров).` : "";
  body.innerHTML = `
    <div class="tiles">
      ${tile(fmtNum(t.stories), "историй")}
      ${tile(fmtNum(t.views), "просмотров всего")}
      ${tile(fmtNum(t.avg_views), "в среднем на историю")}
      ${tile(fmtNum(t.reactions), "реакций")}
      ${tile(fmtNum(t.unique_viewers), "разных зрителей")}
    </div>
    <div class="panel chart" id="an-chart"><h2>Просмотры последних историй</h2>
      <div class="muted small">${best}</div><div id="an-svg"></div></div>
    ${a.emoji.length ? `<div class="panel block" style="max-width:none"><h2>Реакции</h2><div class="emoji-row">${a.emoji.map(([e, n]) => `<span>${esc(e)} ${fmtNum(n)}</span>`).join("")}</div></div>` : ""}
    <div class="two">
      <div class="panel tbl"><h2>Кто смотрит больше всех</h2>
        <div class="muted small">Сколько твоих историй посмотрел человек (из ${t.stories_with_viewers}, по которым есть список зрителей).</div>
        ${a.top_viewers.length ? `<table><tr><th>#</th><th>Кто</th><th class="n">Историй</th><th class="n">Реакций</th><th>Последний раз</th></tr>
        ${a.top_viewers.map((v, i) => `<tr><td class="muted">${i + 1}</td><td>${esc(v.name)} ${v.username ? `<span class="muted">@${esc(v.username)}</span>` : ""}</td>
          <td class="n">${v.seen}</td><td class="n">${v.reacted || ""}</td><td class="muted">${v.last ? fmtDate(v.last) : ""}</td></tr>`).join("")}</table>`
        : `<p class="muted">Зрителей пока нет. Они появятся после «Обновить данные», пока истории свежие.</p>`}
      </div>
      <div class="panel tbl"><h2>Лучшие истории</h2>
        <table><tr><th>Дата</th><th class="n">Просмотры</th><th class="n">Реакции</th><th>Подпись</th></tr>
        ${a.top_stories.map((s) => `<tr><td>${fmtDate(s.date)}</td><td class="n">${fmtNum(s.views)}</td><td class="n">${fmtNum(s.reactions)}</td><td class="muted">${esc((s.caption || "").slice(0, 40))}</td></tr>`).join("")}</table>
      </div>
    </div>`;
  barChart($("#an-svg"), $("#an-chart"), a.series);
}

function niceStep(raw) {
  const p = Math.pow(10, Math.floor(Math.log10(raw || 1)));
  const f = raw / p;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * p;
}
// столбики: один ряд, тонкие, скруглённый верх, подсказка при наведении
function barChart(el, wrap, series) {
  const W = Math.max(320, el.clientWidth || 700), H = 260, P = { l: 52, r: 10, t: 14, b: 30 };
  const n = series.length;
  if (!n) { el.innerHTML = ""; return; }
  const max = Math.max(1, ...series.map((s) => s.views));
  const step = niceStep(max / 4), top = Math.ceil(max / step) * step;
  const iw = W - P.l - P.r, ih = H - P.t - P.b;
  const band = iw / n, bw = Math.max(3, Math.min(28, band - 2)), y0 = P.t + ih;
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
    svg += `<path class="bar" data-i="${i}" d="${d}"/>`;
    if (i % every === 0) svg += `<text x="${x + bw / 2}" y="${H - 10}" text-anchor="middle">${new Date(s.date * 1000).toLocaleDateString("ru-RU", { day: "numeric", month: "short" })}</text>`;
    svg += `<rect class="hit" data-i="${i}" x="${P.l + i * band}" y="${P.t}" width="${band}" height="${ih}" fill="transparent"/>`;
  });
  el.innerHTML = svg + "</svg>";
  const tip = $("#tip");
  $$(".hit", el).forEach((h) => {
    h.addEventListener("mousemove", (e) => {
      const s = series[h.dataset.i];
      wrap.classList.add("hovering");
      $$(".bar", el).forEach((b) => b.classList.toggle("hl", b.dataset.i === h.dataset.i));
      tip.innerHTML = `${fmtDate(s.date)}<br>👁 <b>${fmtNum(s.views)}</b> просмотров · ❤️ <b>${fmtNum(s.reactions)}</b>${s.caption ? `<br><span class="muted">${esc(s.caption.slice(0, 40))}</span>` : ""}`;
      tip.classList.remove("hidden");
      tip.style.left = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8) + "px";
      tip.style.top = e.clientY + 14 + "px";
    });
    h.addEventListener("mouseleave", () => { wrap.classList.remove("hovering"); tip.classList.add("hidden"); });
  });
}

// ---------- старт ----------
loadSettings().catch(() => {});
refreshTg();
