/* ===== AI 學習嚮導 — 前端邏輯 ===== */
"use strict";

/* ---------- 基礎工具 ---------- */
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

function esc(s) {
  return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

/* 極簡 Markdown 渲染（heading / list / table / code / quote / bold / code / link） */
function inline(s) {
  s = esc(s);
  s = s.replace(/`([^`]+)`/g, "<code>$1</code>");
  s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  s = s.replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
  return s;
}

function renderTable(rows) {
  if (rows.length < 2) return "";
  const head = rows[0].split("|").map((c) => c.trim()).filter(Boolean);
  const body = rows.slice(1).map((r) => r.split("|").map((c) => c.trim()).filter(Boolean));
  let h = "<table><thead><tr>" + head.map((c) => `<th>${inline(c)}</th>`).join("") + "</tr></thead><tbody>";
  for (const row of body) {
    h += "<tr>" + row.map((c) => `<td>${inline(c)}</td>`).join("") + "</tr>";
  }
  return h + "</tbody></table>";
}

function md(src) {
  const lines = String(src).split("\n");
  let html = "";
  let inCode = false, codeBuf = [], listTag = null, tableBuf = [];

  const flushList = () => { if (listTag) { html += `</${listTag}>`; listTag = null; } };
  const flushTable = () => { if (tableBuf.length) { html += renderTable(tableBuf); tableBuf = []; } };

  for (const line of lines) {
    const t = line.trim();
    if (t.startsWith("```")) {
      if (inCode) { html += "<pre>" + esc(codeBuf.join("\n")) + "</pre>"; codeBuf = []; inCode = false; }
      else { flushList(); flushTable(); inCode = true; }
      continue;
    }
    if (inCode) { codeBuf.push(line); continue; }
    if (!t) { flushList(); flushTable(); continue; }

    if (/^\|.*\|$/.test(t)) { flushList(); tableBuf.push(t); continue; }
    flushTable();

    if (/^#{1,5}\s/.test(t)) {
      flushList();
      const level = t.match(/^#+/)[0].length;
      html += `<h${Math.min(level + 1, 5)}>${inline(t.replace(/^#+\s*/, ""))}</h${Math.min(level + 1, 5)}>`;
    } else if (/^>\s?/.test(t)) {
      flushList();
      html += `<blockquote>${inline(t.replace(/^>\s?/, ""))}</blockquote>`;
    } else if (/^---+$/.test(t)) {
      flushList();
      html += "<hr>";
    } else if (/^[-*]\s+/.test(t)) {
      if (listTag !== "ul") { flushList(); html += "<ul>"; listTag = "ul"; }
      html += `<li>${inline(t.replace(/^[-*]\s+/, ""))}</li>`;
    } else if (/^\d+[.、)]\s+/.test(t)) {
      if (listTag !== "ol") { flushList(); html += "<ol>"; listTag = "ol"; }
      html += `<li>${inline(t.replace(/^\d+[.、)]\s+/, ""))}</li>`;
    } else {
      flushList();
      html += `<p>${inline(t)}</p>`;
    }
  }
  flushList(); flushTable();
  if (inCode) html += "<pre>" + esc(codeBuf.join("\n")) + "</pre>";
  return html;
}

async function api(path, options = {}) {
  const resp = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!resp.ok) {
    let detail = "";
    try { detail = (await resp.json()).detail || ""; } catch (e) { /* ignore */ }
    throw new Error(detail || `HTTP ${resp.status}`);
  }
  return resp.json();
}

/* ---------- 頁籤 ---------- */
$$("#tabs button").forEach((btn) => {
  btn.addEventListener("click", () => {
    $$("#tabs button").forEach((b) => b.classList.toggle("active", b === btn));
    $$("main").forEach((m) => m.classList.remove("active"));
    $("#view-" + btn.dataset.view).classList.add("active");
  });
});

/* ---------- 健康檢查 ---------- */
async function checkHealth() {
  try {
    const h = await api("/api/health");
    const dot = $("#health-dot");
    dot.classList.toggle("ok", h.api_key_set);
    dot.classList.toggle("bad", !h.api_key_set);
    $("#health-text").textContent =
      (h.api_key_set ? "DeepSeek ✓" : "未設 API key") +
      ` · 課程 ${h.curriculum_files} 份` +
      (h.projects_dir_set ? "" : " · 未設 PROJECTS_DIR");
  } catch (e) {
    $("#health-dot").classList.add("bad");
    $("#health-text").textContent = "伺服器未啟動";
  }
}

/* ---------- 對話（SSE 串流） ---------- */
const TOPICS = [
  ["agent-basics", "基礎概念：Chatbot / Workflow / Agent / Multi-Agent"],
  ["agent-loop", "Agent Loop（ReAct、observe→think→act）"],
  ["tools-design", "工具設計"],
  ["context-engineering", "上下文工程"],
  ["rag", "RAG 檢索增強生成"],
  ["evaluation", "評測與評估"],
  ["multi-agent", "多智能體與框架"],
  ["security", "安全與守則（Guardrails）"],
  ["mcp", "MCP / Skills 協定"],
  ["memory", "Agent 記憶"],
  ["finetuning", "微調與後訓練"],
  ["deployment", "部署與項目包裝"],
];

const chatLog = $("#chat-log");
let streaming = false;

function addUserMsg(text) {
  const div = document.createElement("div");
  div.className = "msg user";
  div.innerHTML = `<div class="avatar">我</div><div class="bubble"></div>`;
  div.querySelector(".bubble").textContent = text;
  chatLog.appendChild(div);
  chatLog.scrollTop = chatLog.scrollHeight;
  return div;
}

function addTutorMsg() {
  const div = document.createElement("div");
  div.className = "msg tutor";
  div.innerHTML = `<div class="avatar">學</div><div class="bubble"></div><div class="chips"></div>`;
  div.querySelector(".bubble").innerHTML = `<span class="typing"><i></i><i></i><i></i></span>`;
  chatLog.appendChild(div);
  chatLog.scrollTop = chatLog.scrollHeight;
  return div;
}

function addChip(container, cls, text) {
  const chip = document.createElement("span");
  chip.className = "chip " + cls;
  chip.textContent = text;
  container.appendChild(chip);
}

async function sendChat(message) {
  if (streaming) return;
  streaming = true;
  $("#chat-send").disabled = true;
  addUserMsg(message);

  const tutor = addTutorMsg();
  const bubble = tutor.querySelector(".bubble");
  const chips = tutor.querySelector(".chips");
  let raw = "";

  const handleEvent = (evt) => {
    switch (evt.type) {
      case "status":
        addChip(chips, "status", evt.message);
        break;
      case "tool":
        addChip(chips, "tool", "🔧 " + evt.name);
        break;
      case "token":
        if (!raw && bubble.querySelector(".typing")) bubble.innerHTML = "";
        raw += evt.content;
        bubble.innerHTML = md(raw);
        chatLog.scrollTop = chatLog.scrollHeight;
        break;
      case "done":
        bubble.innerHTML = md(evt.content);
        break;
      case "error":
        addChip(chips, "error", "⚠ 錯誤");
        if (!raw) bubble.innerHTML = `<p>${esc(evt.message)}</p>`;
        else bubble.innerHTML += `<p style="color:var(--accent-deep)">（${esc(evt.message)}）</p>`;
        break;
    }
  };

  try {
    const resp = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message }),
    });
    if (!resp.ok) {
      let detail = "";
      try { detail = (await resp.json()).detail || ""; } catch (e) { /* ignore */ }
      throw new Error(detail || `HTTP ${resp.status}`);
    }
    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buf = "";
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      let idx;
      while ((idx = buf.indexOf("\n\n")) !== -1) {
        const rawEvt = buf.slice(0, idx);
        buf = buf.slice(idx + 2);
        if (rawEvt.startsWith("data: ")) {
          try { handleEvent(JSON.parse(rawEvt.slice(6))); } catch (e) { /* skip bad frame */ }
        }
      }
    }
  } catch (err) {
    addChip(tutor.querySelector(".chips"), "error", "⚠ 連線錯誤");
    if (!raw) bubble.innerHTML = `<p>${esc(err.message)}</p>`;
  } finally {
    streaming = false;
    $("#chat-send").disabled = false;
    if (bubble.querySelector(".typing")) bubble.innerHTML = "<p>（冇收到回覆）</p>";
  }
}

const input = $("#chat-input");
function submitInput() {
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  input.style.height = "auto";
  sendChat(text);
}
$("#chat-send").addEventListener("click", submitInput);
input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submitInput(); }
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight, 140) + "px";
});
$$("#suggest-row button").forEach((b) => {
  b.addEventListener("click", () => {
    input.value = b.dataset.q;
    submitInput();
  });
});

/* ---------- 計劃進度 ---------- */
function statusMark(s) { return s === "completed" ? "✅" : s === "in_progress" ? "🟦" : "⬜"; }

async function renderPlan() {
  const box = $("#plan-list");
  try {
    const plan = await api("/api/plan");
    box.innerHTML = plan.map((p) => `
      <div class="plan-item">
        <span class="mark">${statusMark(p.status)}</span>
        <span class="p-title">${esc(p.title)}</span>
        <span class="p-stage">${esc(p.stage)}</span>
        <button data-id="${p.module_id}" data-status="in_progress">開始</button>
        <button data-id="${p.module_id}" data-status="completed">完成</button>
      </div>`).join("");
    $$("#plan-list button").forEach((b) => b.addEventListener("click", async () => {
      try {
        await api(`/api/plan/${b.dataset.id}/status`, { method: "POST", body: JSON.stringify({ status: b.dataset.status }) });
        renderPlan();
      } catch (e) { alert(e.message); }
    }));
  } catch (e) {
    box.innerHTML = `<div class="empty">載入失敗：${esc(e.message)}</div>`;
  }
}

async function renderLevels() {
  const box = $("#level-bars");
  try {
    const levels = await api("/api/levels");
    if (!levels.length) { box.innerHTML = `<div class="empty">未有水平記錄。</div>`; return; }
    box.innerHTML = levels.map((l) => `
      <div class="level-row">
        <span class="lv-name" title="${esc(l.topic)}">${esc(l.topic)}</span>
        <span class="lv-bar"><i style="width:${Math.max(2, l.level * 20)}%"></i></span>
        <span class="lv-val">${l.level.toFixed(1)} · ${esc(l.label)}</span>
      </div>`).join("");
  } catch (e) {
    box.innerHTML = `<div class="empty">載入失敗：${esc(e.message)}</div>`;
  }
}

async function renderWeakPoints() {
  const box = $("#weak-points");
  try {
    const p = await api("/api/progress");
    const weak = p.weak_points || [];
    box.innerHTML = weak.length
      ? weak.map((w) => `<div class="weak-item"><b>${esc(w.topic)}</b><br><span class="w-reason">${esc(w.reason)}（${w.count} 次測驗）</span></div>`).join("")
      : `<div class="empty">暫時冇明顯弱點。</div>`;
  } catch (e) {
    box.innerHTML = `<div class="empty">載入失敗：${esc(e.message)}</div>`;
  }
}

/* 水平趨勢圖（SVG 折線） */
function drawChart(topicKey, label) {
  const box = $("#level-chart");
  api(`/api/levels/history?topic_key=${encodeURIComponent(topicKey)}`).then((hist) => {
    if (!hist || hist.length < 1) {
      box.innerHTML = `<div class="empty">呢個主題未有歷史記錄。</div>`;
      return;
    }
    const W = 620, H = 210, padL = 34, padR = 14, padT = 14, padB = 30;
    const maxV = 5;
    const xs = (i) => padL + (i * (W - padL - padR)) / Math.max(1, hist.length - 1);
    const ys = (v) => padT + (H - padT - padB) * (1 - v / maxV);
    let points = hist.map((h, i) => `${xs(i).toFixed(1)},${ys(h.level).toFixed(1)}`).join(" ");
    let grid = "";
    for (let v = 0; v <= 5; v++) {
      const y = ys(v);
      grid += `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="rgba(32,32,27,0.10)"/>`;
      grid += `<text x="${padL - 6}" y="${y + 4}" text-anchor="end" font-size="10" fill="#8a8575">${v}</text>`;
    }
    const first = hist[0].updated_at.slice(5, 16), last = hist[hist.length - 1].updated_at.slice(5, 16);
    box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto">
      ${grid}
      <polyline points="${points}" fill="none" stroke="#b03a2e" stroke-width="2.5" stroke-linejoin="round"/>
      ${hist.map((h, i) => `<circle cx="${xs(i)}" cy="${ys(h.level)}" r="3.5" fill="#b03a2e"><title>${esc(h.updated_at)} · ${h.level}</title></circle>`).join("")}
      <text x="${padL}" y="${H - 8}" font-size="10" fill="#8a8575">${esc(first)}</text>
      <text x="${W - padR}" y="${H - 8}" text-anchor="end" font-size="10" fill="#8a8575">${esc(last)}</text>
      <text x="${(W - padR + padL) / 2}" y="${H - 8}" text-anchor="middle" font-size="10" fill="#5c584b">${esc(label)} · 水平趨勢</text>
    </svg>`;
  }).catch((e) => { box.innerHTML = `<div class="empty">${esc(e.message)}</div>`; });
}

/* 測驗 */
function fillTopicSelects() {
  const opts = TOPICS.map(([k, l]) => `<option value="${k}">${esc(l)}</option>`).join("");
  $("#quiz-topic").innerHTML = opts;
  $("#chart-topic").innerHTML = opts;
  $("#chart-topic").addEventListener("change", (e) => {
    const [k, l] = TOPICS.find(([key]) => key === e.target.value);
    drawChart(k, l);
  });
  drawChart("agent-loop", TOPICS.find(([k]) => k === "agent-loop")[1]);
}

$("#quiz-generate").addEventListener("click", async () => {
  const topicKey = $("#quiz-topic").value;
  const topic = TOPICS.find(([k]) => k === topicKey)[1];
  const difficulty = $("#quiz-difficulty").value || null;
  const box = $("#quiz-questions");
  box.innerHTML = `<div class="empty"><span class="spinner"></span>出題中…</div>`;
  try {
    const data = await api("/api/quiz/generate", { method: "POST", body: JSON.stringify({ topic, difficulty }) });
    box.innerHTML = data.questions.map((q, i) => `
      <div class="q-item" data-idx="${i}">
        <div class="q-text">${i + 1}. ${esc(q.question)}</div>
        ${(q.options || []).map((o, j) => `
          <label><input type="radio" name="q${i}" value="${esc(o)}"> ${esc(o)}</label>`).join("")}
        <button class="q-submit">提交答案</button>
        <div class="q-result" hidden></div>
      </div>`).join("");
    box.querySelectorAll(".q-item").forEach((item, i) => {
      const q = data.questions[i];
      item.querySelectorAll("label").forEach((lab) => lab.addEventListener("click", () => {
        item.querySelectorAll("label").forEach((l) => l.classList.remove("selected"));
        lab.classList.add("selected");
      }));
      item.querySelector(".q-submit").addEventListener("click", async () => {
        const selected = item.querySelector('input[type="radio"]:checked');
        const userAnswer = selected ? selected.value : "(冇揀答案)";
        const resBox = item.querySelector(".q-result");
        resBox.hidden = false;
        resBox.innerHTML = `<span class="spinner"></span>評分中…`;
        try {
          const r = await api("/api/quiz/submit", {
            method: "POST",
            body: JSON.stringify({
              topic_key: topicKey, topic, difficulty: data.difficulty, question: q.question,
              user_answer: userAnswer, correct_answer: q.answer,
            }),
          });
          resBox.className = "q-result " + (r.correct ? "good" : "bad");
          resBox.innerHTML = `
            <div class="g">${r.grade} 分 · ${r.correct ? "✅ 正確" : "❌ 錯誤"}</div>
            <div><b>正確答案：</b>${esc(r.correct_answer)}</div>
            <div><b>解釋：</b>${esc(r.explanation)}</div>
            <div><b>回饋：</b>${esc(r.feedback)}</div>
            <div class="mono" style="font-size:12px;color:var(--ink-soft)">「${esc(topicKey)}」水平更新：${r.new_level}/5</div>`;
          renderLevels(); renderWeakPoints(); renderQuizHistory();
        } catch (e) {
          resBox.className = "q-result bad";
          resBox.innerHTML = esc(e.message);
        }
      });
    });
  } catch (e) {
    box.innerHTML = `<div class="empty">出題失敗：${esc(e.message)}</div>`;
  }
});

async function renderQuizHistory() {
  const box = $("#quiz-history");
  try {
    const rows = await api("/api/quiz/history?limit=20");
    box.innerHTML = rows.length
      ? `<table class="hist"><tr><th>時間</th><th>主題</th><th>難度</th><th>分數</th><th>題目</th></tr>` +
        rows.map((r) => `<tr>
          <td class="mono">${esc((r.created_at || "").slice(5, 16))}</td>
          <td>${esc(r.topic)}</td>
          <td>${esc(r.difficulty)}</td>
          <td class="${r.grade >= 60 ? "grade-good" : "grade-bad"}">${r.grade}</td>
          <td>${esc(String(r.question).slice(0, 34))}${String(r.question).length > 34 ? "…" : ""}</td>
        </tr>`).join("") + `</table>`
      : `<div class="empty">未有測驗記錄，去上面出題考自己！</div>`;
  } catch (e) {
    box.innerHTML = `<div class="empty">${esc(e.message)}</div>`;
  }
}

/* ---------- 實戰項目 ---------- */
const PROJECT_PATHS = {
  "7days": "00-getting-started/02-first-7-days.md",
  "paper-agent": "projects/01-paper-agent/README.md",
  "travel-agent": "projects/02-travel-agent/README.md",
  "web-agent": "projects/03-web-agent/README.md",
  "end-to-end": "projects/04-end-to-end-projects/README.md",
  "workflows": "projects/05-agent-workflows/README.md",
  "collections": "projects/06-project-collections/README.md",
};

$$(".project-card").forEach((card) => {
  card.addEventListener("click", async () => {
    $$(".project-card").forEach((c) => c.classList.remove("active"));
    card.classList.add("active");
    const pane = $("#practice-pane");
    pane.innerHTML = `<div class="empty"><span class="spinner"></span>載入中…</div>`;
    try {
      const doc = await api(`/api/curriculum/file?path=${encodeURIComponent(PROJECT_PATHS[card.dataset.key])}`);
      pane.innerHTML = `<div class="chapter-label">${esc(card.dataset.label)}</div>` + md(doc.content);
    } catch (e) {
      pane.innerHTML = `<div class="empty">載入失敗：${esc(e.message)}<br>可能要執行 scripts/sync_curriculum.py 同步課程。</div>`;
    }
  });
});

/* ---------- 項目評審 ---------- */
async function renderProjects() {
  const box = $("#project-list");
  try {
    const projects = await api("/api/projects");
    box.innerHTML = projects.length
      ? projects.map((p) => `
        <div class="proj-list-item">
          <span class="proj-name">📁 ${esc(p.name)}</span>
          ${p.has_readme ? '<span class="tag">README</span>' : ""}
          <button class="q-submit" data-name="${esc(p.name)}">評審</button>
        </div>`).join("")
      : `<div class="empty">PROJECTS_DIR 未設定或冇項目。<br>喺 .env 設定 PROJECTS_DIR 指向你放項目嘅目錄，然後重啟。</div>`;
    $$("#project-list .q-submit").forEach((b) => b.addEventListener("click", async () => {
      const report = $("#review-report");
      report.innerHTML = `<div class="empty"><span class="spinner"></span>評審緊「${esc(b.dataset.name)}」…<br>（會讀取最多 15 個文字檔，可能要等一陣）</div>`;
      try {
        const r = await api("/api/projects/review", { method: "POST", body: JSON.stringify({ project_name: b.dataset.name }) });
        report.innerHTML = `
          <div class="chapter-label">${esc(r.project_name)}</div>
          <h2 style="margin-top:0">總評</h2><p>${esc(r.summary)}</p>
          <h2>做得好嘅地方</h2><ul class="rs">${r.strengths.map((s) => `<li>${esc(s)}</li>`).join("")}</ul>
          <h2>可以改進嘅地方</h2><ul class="rs">${r.gaps.map((g) => `<li>${esc(g)}</li>`).join("")}</ul>
          <h2>思考問題</h2><ul class="rs">${r.questions.map((q) => `<li>${esc(q)}</li>`).join("")}</ul>
          <h2>建議下一步</h2><ul class="rs">${r.next_steps.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>
          <h2>已檢視檔案</h2><div>${r.files_reviewed.map((f) => `<span class="tag">${esc(f)}</span>`).join("")}</div>`;
        renderReviewHistory();
      } catch (e) {
        report.innerHTML = `<div class="empty">評審失敗：${esc(e.message)}</div>`;
      }
    }));
  } catch (e) {
    box.innerHTML = `<div class="empty">${esc(e.message)}</div>`;
  }
}

async function renderReviewHistory() {
  const box = $("#review-history");
  try {
    const rows = await api("/api/reviews?limit=10");
    box.innerHTML = rows.length
      ? rows.map((r) => `<div class="proj-list-item">
          <span class="proj-name">📄 ${esc(r.project_name)}</span>
          <span class="tag">${esc((r.reviewed_at || "").slice(0, 10))}</span>
        </div>`).join("")
      : `<div class="empty">未有評審記錄。</div>`;
  } catch (e) {
    box.innerHTML = `<div class="empty">${esc(e.message)}</div>`;
  }
}

/* ---------- 初始化 ---------- */
function init() {
  checkHealth();
  fillTopicSelects();
  renderPlan();
  renderLevels();
  renderWeakPoints();
  renderQuizHistory();
  renderProjects();
  renderReviewHistory();
}
init();
