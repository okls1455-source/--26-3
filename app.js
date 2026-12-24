const DAYS = {
  1: "Понедельник", 2: "Вторник", 3: "Среда", 4: "Четверг", 5: "Пятница"
};
const SUBJECTS = [
  "Высшая математика",
  "История России",
  "Иностранный язык",
  "Начертательная геометрия",
  "Введение в информационные технологии",
  "Риторика и деловой этикет",
  "Основы экономики",
  "Основы российской государственности",
  "Концепции современного естествознания",
  "Физическая культура и спорт",
  "Общие материалы"
];
const CATEGORIES = [
  "лекции", "практические работы", "лабораторные работы",
  "методические указания", "учебники и пособия", "презентации",
  "конспекты", "примеры решений", "экзаменационные материалы", "прочее"
];
const HW_STATUSES = [
  "новое задание", "в работе", "выполнено", "срок сдачи приближается", "срок выполнения прошёл"
];

let state = {
  user: null,
  currentWeek: "odd",
  page: "home",
  schWeekFilter: "odd",
  schDay: (new Date().getDay() >= 1 && new Date().getDay() <= 5) ? new Date().getDay() : 1,
};

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, m => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[m]));
}

function fmtSize(b) {
  if (!b) return "";
  if (b < 1024) return b + " Б";
  if (b < 1024 * 1024) return (b / 1024).toFixed(1) + " КБ";
  return (b / 1024 / 1024).toFixed(1) + " МБ";
}

function isAdmin() {
  return state.user && (state.user.role === "admin" || state.user.role === "starosta");
}

function toast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.add("show");
  setTimeout(() => el.classList.remove("show"), 2600);
}

function openModal(html) {
  document.getElementById("modalBox").innerHTML = html;
  document.getElementById("modalBackdrop").classList.add("open");
}

function closeModal() {
  document.getElementById("modalBackdrop").classList.remove("open");
}

async function api(url, opts = {}) {
  const res = await fetch(url, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || "Ошибка запроса");
  return data;
}

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  try { localStorage.setItem("tx_portal_theme", theme); } catch {}
  updateThemeBtn();
}

function updateThemeBtn() {
  const btn = document.getElementById("themeBtn");
  if (!btn) return;
  const cur = document.documentElement.getAttribute("data-theme") || "light";
  btn.textContent = cur === "dark" ? "☀️" : "🌙";
  btn.title = cur === "dark" ? "Включить светлую тему" : "Включить тёмную тему";
}

function toggleTheme() {
  const cur = document.documentElement.getAttribute("data-theme") || "light";
  applyTheme(cur === "dark" ? "light" : "dark");
}

function updateAuthBtn() {
  const btn = document.getElementById("authBtn");
  if (state.user) {
    const roleTag = state.user.role === "admin" ? " (Админ)" : state.user.role === "starosta" ? " (Староста)" : "";
    btn.textContent = state.user.full_name.split(" ")[0] + roleTag;
    btn.classList.remove("primary");
    btn.onclick = openProfileModal;
  } else {
    btn.textContent = "Войти";
    btn.classList.add("primary");
    btn.onclick = openAuthModal;
  }
}

function setActiveNav(page) {
  document.querySelectorAll("[data-page]").forEach(b => {
    b.classList.toggle("active", b.dataset.page === page);
  });
}

function navigate(page) {
  state.page = page;
  setActiveNav(page);
  render();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

document.querySelectorAll("[data-page]").forEach(b => {
  b.addEventListener("click", () => navigate(b.dataset.page));
});

// ============================================================
// AUTH MODALS
// ============================================================
function openAuthModal(tab = "login") {
  openModal(`
    <div class="modal-head">
      <h3>${tab === "login" ? "Вход на портал" : "Регистрация участника"}</h3>
      <button class="close-x" onclick="closeModal()">×</button>
    </div>
    <div class="auth-emblem">
      <span class="emblem-wrap">
        <img src="/static/spmi-emblem.png" alt="Герб Санкт-Петербургского горного университета" class="emblem-img" />
      </span>
      <div>
        <div style="font-weight:700;font-size:14px">ТХ 26-3 | Студенческий портал</div>
        <div class="card-meta">Санкт-Петербургский горный университет</div>
      </div>
    </div>
    <div class="seg" style="margin-bottom:14px;width:100%">
      <button style="flex:1" class="${tab==='login'?'active':''}" onclick="openAuthModal('login')">Вход</button>
      <button style="flex:1" class="${tab==='reg'?'active':''}" onclick="openAuthModal('reg')">Регистрация</button>
    </div>
    ${tab === "login" ? `
      <form onsubmit="submitLogin(event)">
        <div class="field"><label>Логин</label><input class="input" name="username" required placeholder="starosta или student"/></div>
        <div class="field"><label>Пароль</label><input class="input" type="password" name="password" required placeholder="Введите пароль"/></div>
        <button class="btn btn-primary" style="width:100%;justify-content:center" type="submit">Войти</button>
      </form>
      <div class="card-meta" style="margin-top:12px;line-height:1.6">
        Демо-аккаунты:<br/>
        • Староста / Админ: <b>starosta</b> / <b>TX263Admin!</b><br/>
        • Участник: <b>student</b> / <b>TX263Student!</b>
      </div>
    ` : `
      <form onsubmit="submitRegister(event)">
        <div class="field"><label>Имя и фамилия</label><input class="input" name="full_name" required placeholder="Анна Смирнова"/></div>
        <div class="field"><label>Логин</label><input class="input" name="username" required minlength="3"/></div>
        <div class="field"><label>Пароль</label><input class="input" type="password" name="password" required minlength="6"/></div>
        <div class="field"><label>Код приглашения группы</label><input class="input" name="invite_code" required placeholder="TX263"/></div>
        <button class="btn btn-primary" style="width:100%;justify-content:center" type="submit">Зарегистрироваться</button>
      </form>
    `}
  `);
}

async function submitLogin(e) {
  e.preventDefault();
  const fd = new FormData(e.target);
  try {
    const r = await api("/api/login", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(Object.fromEntries(fd.entries()))
    });
    state.user = r.user;
    updateAuthBtn(); closeModal(); toast("Добро пожаловать, " + r.user.full_name + "!"); render();
  } catch (err) { toast(err.message); }
}

async function submitRegister(e) {
  e.preventDefault();
  const fd = new FormData(e.target);
  try {
    const r = await api("/api/register", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(Object.fromEntries(fd.entries()))
    });
    state.user = r.user;
    updateAuthBtn(); closeModal(); toast("Регистрация выполнена!"); render();
  } catch (err) { toast(err.message); }
}

function openProfileModal() {
  openModal(`
    <div class="modal-head"><h3>Профиль</h3><button class="close-x" onclick="closeModal()">×</button></div>
    <div class="card" style="margin-bottom:14px">
      <div class="card-title">${esc(state.user.full_name)}</div>
      <div class="card-meta">@${esc(state.user.username)} · ${esc(state.user.status)}</div>
      <div style="margin-top:8px"><span class="pill ${isAdmin()?'pill-amber':'pill-blue'}">${esc(state.user.role)}</span></div>
    </div>
    <button class="btn btn-danger" style="width:100%;justify-content:center" onclick="logout()">Выйти из аккаунта</button>
  `);
}

async function logout() {
  await api("/api/logout", { method: "POST" });
  state.user = null; updateAuthBtn(); closeModal(); toast("Вы вышли из аккаунта"); render();
}

function openPreviewModal(attId, name) {
  const lower = (name || "").toLowerCase();
  const isPdf = lower.endsWith(".pdf");
  const isImg = /\.(png|jpe?g|gif|webp|svg)$/.test(lower);
  const url = `/api/attachments/${attId}/view`;
  openModal(`
    <div class="modal-head">
      <h3 style="font-size:15px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:75%">${esc(name)}</h3>
      <button class="close-x" onclick="closeModal()">×</button>
    </div>
    <div style="margin-bottom:10px;display:flex;gap:8px;flex-wrap:wrap">
      <a class="btn btn-sm btn-primary" href="${url}" target="_blank" rel="noopener">↗ Открыть в новой вкладке</a>
      <a class="btn btn-sm" href="/api/attachments/${attId}/download">⬇ Скачать</a>
    </div>
    ${isPdf
      ? `<iframe src="${url}" style="width:100%;height:70vh;border:1px solid var(--border);border-radius:10px;background:#fff"></iframe>`
      : isImg
        ? `<img src="${url}" alt="${esc(name)}" style="max-width:100%;max-height:70vh;border-radius:10px;display:block;margin:0 auto"/>`
        : `<div class="card-meta">Предпросмотр для этого формата недоступен — нажмите «Скачать».</div>`
    }
  `);
}

function renderAttChip(a) {
  const lower = (a.original_name || "").toLowerCase();
  const canView = lower.endsWith(".pdf") || /\.(png|jpe?g|gif|webp|svg)$/.test(lower);
  const safeName = esc(a.original_name).replace(/'/g, "&#39;");
  return `<span class="att-chip">
    📎 ${esc(a.original_name)} <span class="card-meta">${fmtSize(a.size_bytes)}</span>
    ${canView ? `<button class="btn btn-sm" style="padding:2px 7px;font-size:11.5px;margin-left:4px" onclick="openPreviewModal(${a.id}, '${safeName}')">👁 Открыть</button>` : ""}
    <a class="btn btn-sm" style="padding:2px 7px;font-size:11.5px" href="/api/attachments/${a.id}/download">⬇</a>
  </span>`;
}

// ============================================================
// PERSONAL HOMEWORK CHECKLIST ("Сдано / Не сдано")
// ============================================================
function _hwKey() {
  return "tx_hw_done_" + (state.user ? state.user.id : "guest");
}
function getMyHwDone() {
  try { return JSON.parse(localStorage.getItem(_hwKey()) || "{}"); } catch { return {}; }
}
function toggleMyHwDone(hwId) {
  const map = getMyHwDone();
  map[hwId] = !map[hwId];
  try { localStorage.setItem(_hwKey(), JSON.stringify(map)); } catch {}
  toast(map[hwId] ? "✅ Отмечено как сдано" : "☐ Отметка снята");
  render();
}

// ============================================================
// RENDER ROUTER
// ============================================================
async function render() {
  const el = document.getElementById("app");
  el.innerHTML = `<div class="card-meta" style="padding:20px 0">Загрузка...</div>`;
  try {
    if (state.page === "home") await renderHome(el);
    else if (state.page === "schedule") await renderSchedule(el);
    else if (state.page === "homework") await renderHomework(el);
    else if (state.page === "materials") await renderMaterials(el);
    else if (state.page === "announcements") await renderAnnouncements(el);
    else if (state.page === "extras") renderExtras(el);
    else if (state.page === "members") await renderMembers(el);
  } catch (err) {
    el.innerHTML = `<div class="card"><div class="card-title">Ошибка</div><div class="card-meta">${esc(err.message)}</div></div>`;
  }
}

// 1. HOME
async function renderHome(el) {
  const d = await api("/api/dashboard");
  state.currentWeek = d.current_week;
  const weekLabel = d.current_week === "odd" ? "Нечётная неделя (I)" : "Чётная неделя (II)";
  const weekPill = d.current_week === "odd" ? "pill-blue" : "pill-amber";

  el.innerHTML = `
    <section class="hero">
      <div class="hero-top">
        <span class="hero-group">ТХ 26-3</span>
        <span class="pill pill-hero">Учебный портал</span>
      </div>
      <h1>Добро пожаловать!</h1>
      <div class="hero-sub">Всё необходимое для учёбы в одном месте — расписание, домашние задания, файлы и объявления старосты.</div>
      <div class="hero-tiles">
        <button class="hero-tile" onclick="navigate('schedule')">
          <span class="ico">📅</span>
          <span class="lbl">Расписание</span>
        </button>
        <button class="hero-tile" onclick="navigate('materials')">
          <span class="ico">📖</span>
          <span class="lbl">Материалы</span>
        </button>
      </div>
    </section>

    <div class="section-head">
      <h2>Ближайшие занятия</h2>
      <span class="pill ${weekPill}">${weekLabel}</span>
    </div>
    <div class="card-meta" style="margin-bottom:8px">${DAYS[d.target_day].toUpperCase()}</div>
    ${d.upcoming_classes.length ? d.upcoming_classes.map(c => `
      <div class="lesson ${c.week_type === 'odd' ? 'odd' : c.week_type === 'even' ? 'even' : ''}">
        <div class="lesson-time">
          <div class="pnum">${c.pair_num}-я пара</div>
          <div class="hrs">${esc(c.time_range)}</div>
        </div>
        <div>
          <div class="lesson-subj">${esc(c.subject)}</div>
          <div class="lesson-info">${esc(c.teacher)} · ${esc(c.room)}</div>
        </div>
        <span class="pill ${c.week_type==='odd'?'pill-blue':c.week_type==='even'?'pill-amber':'pill-gray'}">
          ${c.week_type==='odd'?'I нед.':c.week_type==='even'?'II нед.':'Каждую нед.'}
        </span>
      </div>
    `).join("") : `<div class="card"><div class="card-meta">На этот день занятий нет.</div></div>`}

    <div class="section-head">
      <h2>Важная информация от старосты</h2>
      <button class="btn btn-sm" onclick="navigate('announcements')">Все объявления</button>
    </div>
    ${d.announcements.map(a => `
      <div class="card">
        <div class="card-row">
          <div>
            <div class="card-title">${a.pinned ? "📌 " : ""}${esc(a.title)}</div>
            <div class="card-meta">${esc(a.author_name)} · ${esc(a.created_at)}</div>
          </div>
          ${a.urgency==='urgent'?'<span class="pill pill-red">Срочно</span>':a.urgency==='important'?'<span class="pill pill-amber">Важно</span>':''}
        </div>
        <div class="card-body">${esc(a.body.length > 220 ? a.body.slice(0,220)+'…' : a.body)}</div>
      </div>
    `).join("")}

    <div class="section-head">
      <h2>Последние учебные материалы</h2>
      <button class="btn btn-sm" onclick="navigate('materials')">Вся библиотека</button>
    </div>
    ${d.materials.length ? d.materials.map(m => `
      <div class="card">
        <div class="card-row">
          <div>
            <div class="card-title">📄 ${esc(m.title)}</div>
            <div class="card-meta">${esc(m.subject)} · ${esc(m.category)} · ${esc(m.author_name)}</div>
          </div>
          ${m.attachments && m.attachments[0] ? `<a class="btn btn-sm" href="/api/attachments/${m.attachments[0].id}/download">⬇ Скачать</a>` : ""}
        </div>
      </div>
    `).join("") : `<div class="card"><div class="card-meta">Пока нет материалов.</div></div>`}

    <div class="grid-3" style="margin-top:16px">
      <div class="card" style="text-align:center"><div style="font-size:22px;font-weight:700">${d.stats.homework}</div><div class="card-meta">Домашних заданий</div></div>
      <div class="card" style="text-align:center"><div style="font-size:22px;font-weight:700">${d.stats.materials}</div><div class="card-meta">Файлов и материалов</div></div>
      <div class="card" style="text-align:center"><div style="font-size:22px;font-weight:700">${d.stats.members}</div><div class="card-meta">Участников группы</div></div>
    </div>
  `;
}

// 2. SCHEDULE
async function renderSchedule(el) {
  const data = await api("/api/schedule");
  state.currentWeek = data.current_week;
  const items = data.items;
  const todayIso = new Date().getDay();
  const filtered = items.filter(i =>
    i.day_of_week === state.schDay &&
    (state.schWeekFilter === "all" || i.week_type === "every" || i.week_type === state.schWeekFilter)
  );

  el.innerHTML = `
    <div class="section-head" style="margin-top:0">
      <h2>📅 Расписание группы ТХ 26-3</h2>
      <div style="display:flex;gap:6px;flex-wrap:wrap" class="no-print">
        <a class="btn btn-sm" href="/download/schedule-pdf">⬇ PDF</a>
        <a class="btn btn-sm" href="/download/schedule-xlsx">⬇ Excel</a>
        <button class="btn btn-sm" onclick="window.print()">🖨 Печать</button>
        ${isAdmin() ? `<button class="btn btn-sm btn-primary" onclick="openScheduleModal()">+ Добавить пару</button>` : ""}
      </div>
    </div>

    <div class="toolbar no-print">
      <div class="seg">
        <button class="${state.schWeekFilter==='odd'?'active':''}" onclick="state.schWeekFilter='odd';render()">I неделя (нечётная)</button>
        <button class="${state.schWeekFilter==='even'?'active':''}" onclick="state.schWeekFilter='even';render()">II неделя (чётная)</button>
        <button class="${state.schWeekFilter==='all'?'active':''}" onclick="state.schWeekFilter='all';render()">Обе недели</button>
      </div>
      <div style="display:flex;gap:8px;align-items:center">
        <button class="btn btn-sm" onclick="state.schDay=(new Date().getDay()>=1&&new Date().getDay()<=5)?new Date().getDay():1;state.schWeekFilter=state.currentWeek;render()">Сегодня</button>
        ${isAdmin() ? `<button class="btn btn-sm" onclick="toggleCurrentWeek()">Сменить текущую неделю</button>` : ""}
      </div>
    </div>

    <div class="card-meta" style="margin-bottom:10px">
      Текущая учебная неделя: <b style="color:${state.currentWeek==='odd'?'var(--blue)':'var(--amber)'}">${state.currentWeek==='odd'?'Первая (нечётная) — I':'Вторая (чётная) — II'}</b>
    </div>

    <div class="day-tabs no-print">
      ${[1,2,3,4,5].map(d => `
        <button class="day-tab ${state.schDay===d?'active':''} ${todayIso===d?'today':''}" onclick="state.schDay=${d};render()">
          ${DAYS[d]}${todayIso===d?' · сегодня':''}
        </button>
      `).join("")}
    </div>

    ${filtered.length ? filtered.map(c => `
      <div class="lesson ${c.week_type === 'odd' ? 'odd' : c.week_type === 'even' ? 'even' : ''}">
        <div class="lesson-time">
          <div class="pnum">${c.pair_num}-я пара</div>
          <div class="hrs">${esc(c.time_range)}</div>
        </div>
        <div>
          <div class="lesson-subj">${esc(c.subject)}</div>
          <div class="lesson-info">${esc(c.teacher)}${c.room ? ' · ' + esc(c.room) : ''}${c.campus ? ' (' + esc(c.campus) + ')' : ''}</div>
          ${c.notes ? `<div class="card-meta" style="margin-top:3px;font-style:italic">${esc(c.notes)}</div>` : ""}
        </div>
        <div style="display:flex;align-items:center;gap:6px">
          <span class="pill ${c.week_type==='odd'?'pill-blue':c.week_type==='even'?'pill-amber':'pill-gray'}">
            ${c.week_type==='odd'?'I (нечёт.)':c.week_type==='even'?'II (чёт.)':'Каждую неделю'}
          </span>
          ${isAdmin() ? `<button class="btn btn-sm no-print" onclick='openScheduleModal(${JSON.stringify(c)})'>✏️</button>` : ""}
        </div>
      </div>
    `).join("") : `<div class="card"><div class="card-meta">На выбранный день и неделю занятий нет.</div></div>`}
  `;
}

async function toggleCurrentWeek() {
  const next = state.currentWeek === "odd" ? "even" : "odd";
  try {
    await api("/api/settings/week", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ current_week: next })
    });
    state.currentWeek = next;
    toast("Текущая неделя обновлена"); render();
  } catch (err) { toast(err.message); }
}

function openScheduleModal(item = null) {
  const s = item || { day_of_week: state.schDay, pair_num: 1, time_range: "8.50–10.20", week_type: "every", subject: "", teacher: "", room: "", campus: "", notes: "" };
  openModal(`
    <div class="modal-head"><h3>${item ? "Редактировать пару" : "Добавить пару"}</h3><button class="close-x" onclick="closeModal()">×</button></div>
    <form onsubmit="submitSchedule(event, ${item ? item.id : 'null'})">
      <div class="grid-2">
        <div class="field"><label>День недели</label>
          <select class="select" name="day_of_week">
            ${[1,2,3,4,5].map(d => `<option value="${d}" ${s.day_of_week==d?'selected':''}>${DAYS[d]}</option>`).join("")}
          </select>
        </div>
        <div class="field"><label>№ пары</label><input class="input" type="number" min="1" max="7" name="pair_num" value="${esc(s.pair_num)}"/></div>
      </div>
      <div class="grid-2">
        <div class="field"><label>Время</label><input class="input" name="time_range" value="${esc(s.time_range)}" required/></div>
        <div class="field"><label>Неделя</label>
          <select class="select" name="week_type">
            <option value="every" ${s.week_type==='every'?'selected':''}>Каждую неделю</option>
            <option value="odd" ${s.week_type==='odd'?'selected':''}>I неделя (нечётная)</option>
            <option value="even" ${s.week_type==='even'?'selected':''}>II неделя (чётная)</option>
          </select>
        </div>
      </div>
      <div class="field"><label>Дисциплина</label><input class="input" name="subject" value="${esc(s.subject)}" required/></div>
      <div class="field"><label>Преподаватель</label><input class="input" name="teacher" value="${esc(s.teacher)}"/></div>
      <div class="grid-2">
        <div class="field"><label>Аудитория</label><input class="input" name="room" value="${esc(s.room)}"/></div>
        <div class="field"><label>Корпус</label><input class="input" name="campus" value="${esc(s.campus)}"/></div>
      </div>
      <div class="field"><label>Примечание</label><input class="input" name="notes" value="${esc(s.notes)}"/></div>
      <div style="display:flex;gap:8px;justify-content:space-between">
        ${item ? `<button type="button" class="btn btn-danger" onclick="deleteSchedule(${item.id})">Удалить</button>` : `<span></span>`}
        <button class="btn btn-primary" type="submit">Сохранить</button>
      </div>
    </form>
  `);
}

async function submitSchedule(e, id) {
  e.preventDefault();
  const body = Object.fromEntries(new FormData(e.target).entries());
  try {
    await api(id ? `/api/schedule/${id}` : "/api/schedule", {
      method: id ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    });
    closeModal(); toast("Расписание сохранено"); render();
  } catch (err) { toast(err.message); }
}

async function deleteSchedule(id) {
  if (!confirm("Удалить занятие?")) return;
  try { await api(`/api/schedule/${id}`, { method: "DELETE" }); closeModal(); toast("Удалено"); render(); }
  catch (err) { toast(err.message); }
}

// 3. HOMEWORK + DEADLINES CALENDAR
let _calOffset = 0;
function renderDeadlinesCalendar(hwItems, annItems) {
  const now = new Date();
  const view = new Date(now.getFullYear(), now.getMonth() + _calOffset, 1);
  const year = view.getFullYear();
  const month = view.getMonth();
  const monthsRu = ["Январь","Февраль","Март","Апрель","Май","Июнь","Июль","Август","Сентябрь","Октябрь","Ноябрь","Декабрь"];
  const firstWd = (view.getDay() + 6) % 7; // Mon=0
  const daysInMonth = new Date(year, month + 1, 0).getDate();

  const events = {};
  (hwItems || []).forEach(h => {
    if (!h.due_date) return;
    (events[h.due_date] = events[h.due_date] || []).push({ type: "hw", label: h.subject + ": " + h.title });
  });
  (annItems || []).forEach(a => {
    if (!a.expires_at) return;
    (events[a.expires_at] = events[a.expires_at] || []).push({ type: "ann", label: a.title });
  });

  const cells = [];
  for (let i = 0; i < firstWd; i++) cells.push(`<div></div>`);
  for (let d = 1; d <= daysInMonth; d++) {
    const key = `${year}-${String(month+1).padStart(2,"0")}-${String(d).padStart(2,"0")}`;
    const evs = events[key] || [];
    const isToday = d === now.getDate() && month === now.getMonth() && year === now.getFullYear();
    const hasHw = evs.some(e => e.type === "hw");
    const hasAnn = evs.some(e => e.type === "ann");
    const bg = hasHw ? "var(--amber-bg)" : hasAnn ? "var(--blue-bg)" : isToday ? "var(--surface-2)" : "transparent";
    const bd = isToday ? "1px solid var(--spmi-gold)" : hasHw ? "1px solid var(--spmi-gold)" : hasAnn ? "1px solid var(--spmi-navy-hover)" : "1px solid var(--border)";
    const tip = esc(evs.map(e => e.label).join("\n"));
    cells.push(`<div title="${tip}" style="text-align:center;padding:6px 2px;border-radius:8px;font-size:12.5px;background:${bg};border:${bd};font-weight:${isToday||evs.length?'700':'400'}">${d}${evs.length ? `<div style="font-size:9px;line-height:1;color:var(--spmi-gold)">●</div>` : ""}</div>`);
  }

  return `
    <div class="card" style="margin-bottom:14px">
      <div class="card-row" style="align-items:center;margin-bottom:10px">
        <div class="card-title" style="margin:0">🗓 Календарь дедлайнов — ${monthsRu[month]} ${year}</div>
        <div style="display:flex;gap:6px">
          <button class="btn btn-sm" onclick="_calOffset--;render()">‹</button>
          <button class="btn btn-sm" onclick="_calOffset=0;render()">Сегодня</button>
          <button class="btn btn-sm" onclick="_calOffset++;render()">›</button>
        </div>
      </div>
      <div style="display:grid;grid-template-columns:repeat(7,1fr);gap:4px;font-size:11px;color:var(--muted);text-align:center;margin-bottom:4px">
        <div>Пн</div><div>Вт</div><div>Ср</div><div>Чт</div><div>Пт</div><div>Сб</div><div>Вс</div>
      </div>
      <div style="display:grid;grid-template-columns:repeat(7,1fr);gap:4px">${cells.join("")}</div>
    </div>
  `;
}

async function renderHomework(el) {
  const [data, annData] = await Promise.all([
    api("/api/homework"),
    api("/api/announcements").catch(() => ({ items: [] }))
  ]);
  const myDone = getMyHwDone();
  const doneCount = data.items.filter(h => myDone[h.id]).length;
  el.innerHTML = `
    <div class="section-head" style="margin-top:0">
      <h2>📝 Домашние задания</h2>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
        ${data.items.length ? `<span class="pill pill-emerald">Моё: ${doneCount} из ${data.items.length} сдано</span>` : ""}
        <button class="btn btn-primary btn-sm" onclick="${state.user ? 'openHomeworkModal()' : 'openAuthModal()'}">+ Добавить задание</button>
      </div>
    </div>
    ${renderDeadlinesCalendar(data.items, annData.items)}
    ${data.items.length ? data.items.map(h => `
      <div class="card" style="${myDone[h.id] ? 'opacity:0.82;border-color:rgba(46,155,89,0.45)' : ''}">
        <div class="card-row">
          <div>
            <div class="card-title">${myDone[h.id] ? "✅ " : ""}${esc(h.title)}</div>
            <div class="card-meta">${esc(h.subject)}${h.teacher ? ' · ' + esc(h.teacher) : ''} · Выдано: ${esc(h.issue_date)}${h.due_date ? ' · Срок: ' + esc(h.due_date) : ''} · Автор: ${esc(h.author_name)}</div>
          </div>
          <span class="pill ${h.status==='выполнено'?'pill-emerald':h.status==='срок выполнения прошёл'?'pill-red':h.status==='срок сдачи приближается'?'pill-amber':'pill-blue'}">${esc(h.status)}</span>
        </div>
        ${h.description ? `<div class="card-body">${esc(h.description)}</div>` : ""}
        ${h.attachments && h.attachments.length ? `
          <div class="att-list">
            ${h.attachments.map(renderAttChip).join("")}
          </div>
        ` : ""}
        <div style="margin-top:10px;display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <button class="btn btn-sm ${myDone[h.id] ? 'btn-primary' : ''}" onclick="toggleMyHwDone(${h.id})">
            ${myDone[h.id] ? '✅ Сдано' : '☐ Не сдано'}
          </button>
          ${state.user ? `
            <select class="select" style="width:auto;padding:5px 8px;font-size:12.5px" onchange="updateHwStatus(${h.id}, this.value)">
              ${HW_STATUSES.map(st => `<option ${h.status===st?'selected':''}>${st}</option>`).join("")}
            </select>
          ` : ""}
          ${(state.user && (state.user.id===h.author_id || isAdmin())) ? `<button class="btn btn-sm btn-danger" onclick="deleteHw(${h.id})">Удалить</button>` : ""}
        </div>
      </div>
    `).join("") : `<div class="card"><div class="card-meta">Пока нет домашних заданий. Любой участник группы может добавить первое задание.</div></div>`}
  `;
}

function openHomeworkModal() {
  openModal(`
    <div class="modal-head"><h3>Добавить домашнее задание</h3><button class="close-x" onclick="closeModal()">×</button></div>
    <form onsubmit="submitHomework(event)">
      <div class="field"><label>Название задания</label><input class="input" name="title" required placeholder="Типовой расчёт №1"/></div>
      <div class="field"><label>Дисциплина</label>
        <select class="select" name="subject">${SUBJECTS.map(s => `<option>${esc(s)}</option>`).join("")}</select>
      </div>
      <div class="grid-2">
        <div class="field"><label>Дата выдачи</label><input class="input" type="date" name="issue_date" value="${new Date().toISOString().slice(0,10)}"/></div>
        <div class="field"><label>Срок выполнения</label><input class="input" type="date" name="due_date"/></div>
      </div>
      <div class="field"><label>Преподаватель (необязательно)</label><input class="input" name="teacher"/></div>
      <div class="field"><label>Описание задания</label><textarea class="textarea" name="description"></textarea></div>
      <div class="field"><label>Файлы (можно несколько: PDF, DOCX, XLSX, PPTX, JPG, PNG, ZIP)</label><input class="input" type="file" name="files" multiple/></div>
      <button class="btn btn-primary" style="width:100%;justify-content:center" type="submit">Опубликовать задание</button>
    </form>
  `);
}

async function submitHomework(e) {
  e.preventDefault();
  try {
    await api("/api/homework", { method: "POST", body: new FormData(e.target) });
    closeModal(); toast("Задание добавлено!"); render();
  } catch (err) { toast(err.message); }
}

async function updateHwStatus(id, status) {
  try {
    await api(`/api/homework/${id}/status`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status })
    });
    toast("Статус обновлён"); render();
  } catch (err) { toast(err.message); }
}

async function deleteHw(id) {
  if (!confirm("Удалить домашнее задание?")) return;
  try { await api(`/api/homework/${id}`, { method: "DELETE" }); toast("Удалено"); render(); }
  catch (err) { toast(err.message); }
}

// 4. MATERIALS
async function renderMaterials(el, cat = "", sort = "date", q = "") {
  const params = new URLSearchParams();
  if (cat) params.set("category", cat);
  if (sort) params.set("sort", sort);
  if (q) params.set("q", q);
  const data = await api("/api/materials?" + params.toString());

  el.innerHTML = `
    <div class="section-head" style="margin-top:0">
      <h2>📁 Файлы и материалы</h2>
      <button class="btn btn-primary btn-sm" onclick="${state.user ? 'openMaterialModal()' : 'openAuthModal()'}">+ Загрузить материал</button>
    </div>
    <div class="toolbar">
      <select class="select" style="width:auto" onchange="renderMaterials(document.getElementById('app'), this.value, document.getElementById('matSort').value, document.getElementById('matQ').value)">
        <option value="">Все категории</option>
        ${CATEGORIES.map(c => `<option value="${esc(c)}" ${cat===c?'selected':''}>${esc(c)}</option>`).join("")}
      </select>
      <div style="display:flex;gap:8px;flex:1;max-width:420px">
        <input class="input" id="matQ" value="${esc(q)}" placeholder="Поиск по названию или дисциплине..." onkeydown="if(event.key==='Enter') renderMaterials(document.getElementById('app'), '', document.getElementById('matSort').value, this.value)"/>
        <select class="select" id="matSort" style="width:auto" onchange="renderMaterials(document.getElementById('app'), '', this.value, document.getElementById('matQ').value)">
          <option value="date" ${sort==='date'?'selected':''}>Новые</option>
          <option value="title" ${sort==='title'?'selected':''}>По названию</option>
          <option value="subject" ${sort==='subject'?'selected':''}>По дисциплине</option>
          <option value="downloads" ${sort==='downloads'?'selected':''}>По скачиваниям</option>
        </select>
      </div>
    </div>
    ${data.items.length ? data.items.map(m => `
      <div class="card">
        <div class="card-row">
          <div>
            <div class="card-title">${esc(m.title)}</div>
            <div class="card-meta">${esc(m.subject)} · <span class="pill pill-gray">${esc(m.category)}</span> · ${esc(m.author_name)} · ⬇ ${m.downloads}</div>
          </div>
          ${(state.user && (state.user.id===m.author_id || isAdmin())) ? `<button class="btn btn-sm btn-danger" onclick="deleteMaterial(${m.id})">Удалить</button>` : ""}
        </div>
        ${m.description ? `<div class="card-body">${esc(m.description)}</div>` : ""}
        ${m.attachments && m.attachments.length ? `
          <div class="att-list">
            ${m.attachments.map(renderAttChip).join("")}
          </div>
        ` : ""}
      </div>
    `).join("") : `<div class="card"><div class="card-meta">Материалы не найдены.</div></div>`}
  `;
}

function openMaterialModal() {
  openModal(`
    <div class="modal-head"><h3>Загрузить учебный материал</h3><button class="close-x" onclick="closeModal()">×</button></div>
    <form onsubmit="submitMaterial(event)">
      <div class="field"><label>Название</label><input class="input" name="title" required placeholder="Лекция 1. Пределы"/></div>
      <div class="grid-2">
        <div class="field"><label>Категория</label>
          <select class="select" name="category">${CATEGORIES.map(c => `<option>${esc(c)}</option>`).join("")}</select>
        </div>
        <div class="field"><label>Дисциплина</label>
          <select class="select" name="subject">${SUBJECTS.map(s => `<option>${esc(s)}</option>`).join("")}</select>
        </div>
      </div>
      <div class="field"><label>Описание</label><textarea class="textarea" name="description"></textarea></div>
      <div class="field"><label>Файлы</label><input class="input" type="file" name="files" multiple required/></div>
      <button class="btn btn-primary" style="width:100%;justify-content:center" type="submit">Загрузить на сервер</button>
    </form>
  `);
}

async function submitMaterial(e) {
  e.preventDefault();
  try {
    await api("/api/materials", { method: "POST", body: new FormData(e.target) });
    closeModal(); toast("Материал загружен!"); render();
  } catch (err) { toast(err.message); }
}

async function deleteMaterial(id) {
  if (!confirm("Удалить материал?")) return;
  try { await api(`/api/materials/${id}`, { method: "DELETE" }); toast("Удалено"); render(); }
  catch (err) { toast(err.message); }
}

// 5. ANNOUNCEMENTS + POLLS (СТАРОСТА)
async function renderAnnouncements(el) {
  const [data, pollData] = await Promise.all([
    api("/api/announcements"),
    api("/api/polls").catch(() => ({ items: [] }))
  ]);
  el.innerHTML = `
    <div class="section-head" style="margin-top:0">
      <h2>📢 ВАЖНАЯ ИНФОРМАЦИЯ ОТ СТАРОСТЫ</h2>
      <div style="display:flex;gap:6px;flex-wrap:wrap">
        ${isAdmin() ? `<button class="btn btn-sm" onclick="openPollModal()">📊 + Опрос</button>` : ""}
        ${isAdmin() ? `<button class="btn btn-primary btn-sm" onclick="openAnnModal()">+ Новое объявление</button>` : ""}
      </div>
    </div>
    ${pollData.items.length ? pollData.items.map(p => `
      <div class="card" style="border-color:rgba(197,160,73,0.45)">
        <div class="card-row">
          <div>
            <div class="card-title">📊 ${esc(p.question)}</div>
            <div class="card-meta">${esc(p.author_name)} · ${esc(p.created_at)} · Голосов: ${p.total_votes}</div>
          </div>
          ${isAdmin() ? `<button class="btn btn-sm btn-danger" onclick="deletePoll(${p.id})">Удалить</button>` : ""}
        </div>
        <div style="margin-top:10px;display:flex;flex-direction:column;gap:8px">
          ${p.options.map((opt, idx) => {
            const cnt = p.counts[idx] || 0;
            const pct = p.total_votes ? Math.round((cnt / p.total_votes) * 100) : 0;
            const isMine = p.my_vote === idx;
            return `
              <button class="btn" style="position:relative;overflow:hidden;justify-content:space-between;width:100%;text-align:left;${isMine ? 'border-color:var(--spmi-gold);font-weight:700' : ''}" onclick="${state.user ? `votePoll(${p.id}, ${idx})` : 'openAuthModal()'}">
                <span style="position:absolute;left:0;top:0;bottom:0;width:${pct}%;background:var(--blue-bg);pointer-events:none"></span>
                <span style="position:relative">${isMine ? '✅ ' : ''}${esc(opt)}</span>
                <span style="position:relative" class="card-meta">${cnt} (${pct}%)</span>
              </button>
            `;
          }).join("")}
        </div>
      </div>
    `).join("") : ""}
    ${data.items.map(a => `
      <div class="card" style="${a.urgency==='urgent'?'border-color:rgba(239,68,68,0.45)':a.pinned?'border-color:rgba(245,158,11,0.4)':''}">
        <div class="card-row">
          <div>
            <div class="card-title">${a.pinned ? "📌 " : ""}${esc(a.title)}</div>
            <div class="card-meta">${esc(a.author_name)} · ${esc(a.created_at)}${a.expires_at ? ' · Актуально до: ' + esc(a.expires_at) : ''}</div>
          </div>
          <div style="display:flex;gap:6px;align-items:center">
            ${a.urgency==='urgent'?'<span class="pill pill-red">Срочно</span>':a.urgency==='important'?'<span class="pill pill-amber">Важно</span>':'<span class="pill pill-gray">Информация</span>'}
          </div>
        </div>
        <div class="card-body">${esc(a.body)}</div>
        ${a.attachments && a.attachments.length ? `
          <div class="att-list">
            ${a.attachments.map(at => `<a class="att-chip" href="/api/attachments/${at.id}/download">📎 ${esc(at.original_name)}</a>`).join("")}
          </div>
        ` : ""}
        ${isAdmin() ? `
          <div style="margin-top:10px;display:flex;gap:8px">
            <button class="btn btn-sm" onclick="togglePin(${a.id})">${a.pinned ? "Открепить" : "📌 Закрепить"}</button>
            <button class="btn btn-sm btn-danger" onclick="deleteAnn(${a.id})">Удалить</button>
          </div>
        ` : ""}
      </div>
    `).join("")}
  `;
}

function openAnnModal() {
  openModal(`
    <div class="modal-head"><h3>Новое объявление от старосты</h3><button class="close-x" onclick="closeModal()">×</button></div>
    <form onsubmit="submitAnn(event)">
      <div class="field"><label>Заголовок</label><input class="input" name="title" required/></div>
      <div class="field"><label>Текст объявления</label><textarea class="textarea" name="body" required></textarea></div>
      <div class="grid-2">
        <div class="field"><label>Важность</label>
          <select class="select" name="urgency">
            <option value="normal">Обычное</option>
            <option value="important">Важно</option>
            <option value="urgent">Срочно</option>
          </select>
        </div>
        <div class="field"><label>Актуально до</label><input class="input" type="date" name="expires_at"/></div>
      </div>
      <div class="field"><label><input type="checkbox" name="pinned" value="1"/> Закрепить вверху страницы</label></div>
      <div class="field"><label>Вложения (необязательно)</label><input class="input" type="file" name="files" multiple/></div>
      <button class="btn btn-primary" style="width:100%;justify-content:center" type="submit">Опубликовать</button>
    </form>
  `);
}

async function submitAnn(e) {
  e.preventDefault();
  try {
    await api("/api/announcements", { method: "POST", body: new FormData(e.target) });
    closeModal(); toast("Объявление опубликовано"); render();
  } catch (err) { toast(err.message); }
}

async function togglePin(id) {
  try { await api(`/api/announcements/${id}/pin`, { method: "POST" }); render(); }
  catch (err) { toast(err.message); }
}

async function deleteAnn(id) {
  if (!confirm("Удалить объявление?")) return;
  try { await api(`/api/announcements/${id}`, { method: "DELETE" }); toast("Удалено"); render(); }
  catch (err) { toast(err.message); }
}

function openPollModal() {
  openModal(`
    <div class="modal-head"><h3>📊 Новый опрос</h3><button class="close-x" onclick="closeModal()">×</button></div>
    <form onsubmit="submitPoll(event)">
      <div class="field"><label>Вопрос</label><input class="input" name="question" required placeholder="Перенести консультацию на четверг?"/></div>
      <div class="field"><label>Варианты ответа (по одному в строке)</label><textarea class="textarea" name="options" required placeholder="Да, удобно&#10;Нет, лучше в пятницу&#10;Всё равно"></textarea></div>
      <button class="btn btn-primary" style="width:100%;justify-content:center" type="submit">Опубликовать опрос</button>
    </form>
  `);
}

async function submitPoll(e) {
  e.preventDefault();
  const fd = new FormData(e.target);
  const question = (fd.get("question") || "").trim();
  const options = String(fd.get("options") || "").split("\n").map(s => s.trim()).filter(Boolean);
  try {
    await api("/api/polls", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, options })
    });
    closeModal(); toast("Опрос опубликован!"); render();
  } catch (err) { toast(err.message); }
}

async function votePoll(pollId, optionIndex) {
  try {
    await api(`/api/polls/${pollId}/vote`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ option_index: optionIndex })
    });
    toast("Голос учтён!"); render();
  } catch (err) { toast(err.message); }
}

async function deletePoll(pollId) {
  if (!confirm("Удалить опрос?")) return;
  try { await api(`/api/polls/${pollId}`, { method: "DELETE" }); toast("Опрос удалён"); render(); }
  catch (err) { toast(err.message); }
}

// 6. EXTRAS
function renderExtras(el) {
  el.innerHTML = `
    <div class="section-head" style="margin-top:0"><h2>📚 Дополнительные материалы</h2></div>
    <div class="grid-2">
      <div class="card">
        <div class="card-title">📄 Расписание ТХ 26-3 (PDF)</div>
        <div class="card-meta" style="margin-bottom:10px">Готовый файл A4 для просмотра, печати и пересылки в чат группы.</div>
        <a class="btn btn-primary btn-sm" href="/download/schedule-pdf">⬇ Скачать PDF</a>
      </div>
      <div class="card">
        <div class="card-title">📊 Расписание ТХ 26-3 (Excel)</div>
        <div class="card-meta" style="margin-bottom:10px">Редактируемая таблица Excel с разделёнными неделями I и II.</div>
        <a class="btn btn-sm" href="/download/schedule-xlsx">⬇ Скачать Excel</a>
      </div>
    </div>
    <div class="card">
      <div class="card-title">Инструкция по использованию портала</div>
      <div class="card-body">• Код приглашения для регистрации новых участников группы: <b>TX263</b>
• Добавлять домашние задания и учебные файлы может любой авторизованный участник.
• Редактировать расписание и публиковать официальные объявления может только староста или администратор.</div>
    </div>
  `;
}

// 7. MEMBERS
async function renderMembers(el) {
  const data = await api("/api/members");
  el.innerHTML = `
    <div class="section-head" style="margin-top:0"><h2>👥 Участники группы ТХ 26-3</h2><span class="meta">${data.items.length} чел.</span></div>
    <div class="grid-2">
      ${data.items.map(u => `
        <div class="card">
          <div class="card-row">
            <div>
              <div class="card-title">${esc(u.full_name)}</div>
              <div class="card-meta">${esc(u.status)}</div>
            </div>
            <span class="pill ${u.role==='admin'?'pill-amber':u.role==='starosta'?'pill-emerald':'pill-blue'}">${u.role==='admin'?'Администратор':u.role==='starosta'?'Староста':'Участник'}</span>
          </div>
          ${state.user && state.user.role==='admin' && u.id !== state.user.id ? `
            <div style="margin-top:10px">
              <select class="select" style="width:auto;padding:4px 8px;font-size:12px" onchange="changeRole(${u.id}, this.value)">
                <option value="student" ${u.role==='student'?'selected':''}>Участник</option>
                <option value="starosta" ${u.role==='starosta'?'selected':''}>Староста</option>
                <option value="admin" ${u.role==='admin'?'selected':''}>Администратор</option>
              </select>
            </div>
          ` : ""}
        </div>
      `).join("")}
    </div>
  `;
}

async function changeRole(uid, role) {
  try {
    await api(`/api/members/${uid}/role`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ role })
    });
    toast("Роль обновлена"); render();
  } catch (err) { toast(err.message); }
}

// SEARCH
function openSearchModal() {
  openModal(`
    <div class="modal-head"><h3>🔍 Поиск по порталу</h3><button class="close-x" onclick="closeModal()">×</button></div>
    <input class="input" id="gSearch" placeholder="Введите дисциплину, задание, файл..." oninput="runSearch(this.value)" autofocus/>
    <div id="gSearchOut" style="margin-top:12px"></div>
  `);
}

async function runSearch(q) {
  const out = document.getElementById("gSearchOut");
  if (!q.trim()) { out.innerHTML = ""; return; }
  const r = await api("/api/search?q=" + encodeURIComponent(q));
  const parts = [];
  if (r.schedule.length) parts.push(`<div class="card-meta" style="margin:6px 0">Расписание:</div>` + r.schedule.map(s => `<div class="card" style="padding:10px;cursor:pointer" onclick="state.schDay=${s.day_of_week};closeModal();navigate('schedule')"><b>${esc(s.subject)}</b><div class="card-meta">${DAYS[s.day_of_week]}, ${s.pair_num}-я пара · ${esc(s.teacher)}</div></div>`).join(""));
  if (r.homework.length) parts.push(`<div class="card-meta" style="margin:6px 0">Домашние задания:</div>` + r.homework.map(h => `<div class="card" style="padding:10px;cursor:pointer" onclick="closeModal();navigate('homework')"><b>${esc(h.title)}</b><div class="card-meta">${esc(h.subject)}</div></div>`).join(""));
  if (r.materials.length) parts.push(`<div class="card-meta" style="margin:6px 0">Материалы:</div>` + r.materials.map(m => `<div class="card" style="padding:10px;cursor:pointer" onclick="closeModal();navigate('materials')"><b>${esc(m.title)}</b><div class="card-meta">${esc(m.subject)} · ${esc(m.category)}</div></div>`).join(""));
  if (r.announcements.length) parts.push(`<div class="card-meta" style="margin:6px 0">Объявления:</div>` + r.announcements.map(a => `<div class="card" style="padding:10px;cursor:pointer" onclick="closeModal();navigate('announcements')"><b>${esc(a.title)}</b></div>`).join(""));
  out.innerHTML = parts.length ? parts.join("") : `<div class="card-meta">Ничего не найдено</div>`;
}

// ============================================================
// NOTIFICATIONS (IN-APP + BROWSER NOTIFICATIONS)
// ============================================================
let _lastNotifs = [];
function _getSeenNotifId() {
  try { return parseInt(localStorage.getItem("tx_seen_notif_id") || "0", 10); } catch { return 0; }
}
function _setSeenNotifId(id) {
  try { localStorage.setItem("tx_seen_notif_id", String(id)); } catch {}
}

function updateNotifBadge(items) {
  _lastNotifs = items || [];
  const seen = _getSeenNotifId();
  const unread = _lastNotifs.filter(n => n.id > seen).length;
  const badge = document.getElementById("notifBadge");
  if (!badge) return;
  if (unread > 0) {
    badge.textContent = unread > 9 ? "9+" : String(unread);
    badge.style.display = "inline-block";
  } else {
    badge.style.display = "none";
  }
}

async function pollNotifications(fireBrowserAlert = false) {
  try {
    const d = await api("/api/dashboard");
    const items = d.notifications || [];
    const prevTop = _lastNotifs.length ? _lastNotifs[0].id : 0;
    const newTop = items.length ? items[0].id : 0;
    if (fireBrowserAlert && prevTop > 0 && newTop > prevTop) {
      const fresh = items.filter(n => n.id > prevTop);
      fresh.forEach(n => {
        toast("🔔 " + n.title + ": " + n.message);
        if ("Notification" in window && Notification.permission === "granted") {
          new Notification(n.title, { body: n.message, icon: "/static/spmi-emblem.png" });
        }
      });
    }
    updateNotifBadge(items);
  } catch {}
}

function openNotifModal() {
  const canBrowser = "Notification" in window;
  const perm = canBrowser ? Notification.permission : "unsupported";
  const typeIco = { announcement: "📢", homework: "📝", material: "📁", schedule: "📅" };
  openModal(`
    <div class="modal-head">
      <h3>🔔 Уведомления</h3>
      <button class="close-x" onclick="closeModal()">×</button>
    </div>
    <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px">
      ${canBrowser && perm !== "granted" ? `<button class="btn btn-primary btn-sm" onclick="enableBrowserNotifs()">Включить уведомления браузера</button>` : ""}
      ${perm === "granted" ? `<span class="pill pill-emerald">Уведомления браузера включены</span>` : ""}
      <button class="btn btn-sm" onclick="markAllNotifsRead()">Прочитано</button>
    </div>
    ${_lastNotifs.length ? _lastNotifs.map(n => `
      <div class="card" style="padding:10px 12px;margin-bottom:8px;cursor:pointer" onclick="closeModal();navigate('${n.type==='announcement'?'announcements':n.type==='homework'?'homework':n.type==='material'?'materials':'schedule'}')">
        <div class="card-title" style="font-size:13.5px">${typeIco[n.type] || "🔔"} ${esc(n.title)}</div>
        <div class="card-meta">${esc(n.message)} · ${esc(n.created_at)}</div>
      </div>
    `).join("") : `<div class="card-meta">Пока новых уведомлений нет.</div>`}
  `);
}

function markAllNotifsRead() {
  if (_lastNotifs.length) _setSeenNotifId(_lastNotifs[0].id);
  updateNotifBadge(_lastNotifs);
  toast("Все уведомления отмечены прочитанными");
  closeModal();
}

async function enableBrowserNotifs() {
  if (!("Notification" in window)) return;
  const res = await Notification.requestPermission();
  if (res === "granted") {
    toast("Уведомления браузера включены!");
    new Notification("ТХ 26-3 | Студенческий портал", { body: "Вы будете получать уведомления о новых событиях.", icon: "/static/spmi-emblem.png" });
  }
  openNotifModal();
}

// INIT
(async () => {
  try {
    const me = await api("/api/me");
    state.user = me.user;
    state.currentWeek = me.current_week;
    state.schWeekFilter = me.current_week;
  } catch {}
  updateThemeBtn();
  updateAuthBtn();
  render();
  pollNotifications(false);
  setInterval(() => { if (!document.hidden) pollNotifications(true); }, 120000);
})();
