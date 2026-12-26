"use strict";
const $ = (id) => document.getElementById(id);
const esc = (x) =>
  String(x ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const f = (n) => Number(n).toLocaleString("ko-KR", { maximumFractionDigits: 1 });
const ms = (n) =>
  n == null ? "–" : n < 1000 ? `${Math.round(n)}ms` : `${(n / 1000).toFixed(n < 10000 ? 2 : 1)}초`;
const date = (t) =>
  new Date(t).toLocaleString("ko-KR", {
    hour12: false,
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
const labels = { lead: "팀장", coder: "개발", reviewer: "검증", eval: "평가기" };
const title = {
  plan: "계획",
  build: "코드 작성",
  design: "테스트 설계",
  review: "리뷰",
  grade: "첫 평가",
  repair: "코드 수정",
  recheck: "재평가",
  summary: "결과 종합",
};
const names = {
  "qwen3.5:9b": "Qwen3.5 9B",
  "qwen2.5-coder:7b": "Qwen2.5-Coder 7B",
  "qwen3.5:4b": "Qwen3.5 4B",
};
const shapes = {
  lead: "M12 8v4M5 16v-4h14v4M8 2h8v6H8zM2 16h6v6H2zM16 16h6v6h-6z",
  coder: "M7 6l-5 6 5 6M17 6l5 6-5 6M14 3l-4 18",
  reviewer: "M12 2l8 3v6c0 6-5 9-8 11-3-2-8-5-8-11V5zM8.5 11.5l2.5 2.5 5-5",
  eval: "M2 6l2 2 4-5M12 6h10M2 16l2 2 4-5M12 16h10",
  check: "M4 12l5 5L20 6",
  x: "M6 6l12 12M18 6 6 18",
  arrow: "M4 12h16M14 6l6 6-6 6",
  down: "M6 9l6 6 6-6",
  go: "M9 5l7 7-7 7",
  play: "M6 4v16l14-8z",
  download: "M12 3v12M7 10l5 5 5-5M4 16v4h16v-4",
  timer: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2",
  tokens: "M3 7l9-5 9 5-9 5zM3 12l9 5 9-5M3 17l9 5 9-5",
  retry: "M3 10a9 9 0 1 1 1 7M3 4v6h6",
  doc: "M5 2h10l5 5v15H5zM14 2v6h6M9 12h7M9 16h7",
  copy: "M9 9h12v12H9zM15 5V3H3v12h2",
  info: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 11v5M12 7v.2",
};
const icon = (k) =>
  `<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="${k === "play" ? "currentColor" : "none"}" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="${shapes[k]}"/></svg>`;
document.querySelectorAll("[data-icon]").forEach((s) => (s.innerHTML = icon(s.dataset.icon)));
const query = new URLSearchParams(location.search);
const archiveRoot = "/static/evidence/";
let archive;
const isArchive = (r) => !!archive && r?.id === archive.id;
let state,
  run,
  id,
  focusKey,
  tab = "timeline",
  filter = "all",
  spanId,
  prevState,
  prevRun,
  toastTimer,
  fetchId = 0;
const modeLabel = (r) =>
  isArchive(r) ? "공개 실측 보고서" : r.mode === "live" ? "모델 실측" : "예시 실행";
const badge = (str, cls = "") => `<span class="flag ${cls}">${str}</span>`;
const score = (data) =>
  data
    ? badge(data.passed ? icon("check") + "통과" : icon("x") + "실패", data.passed ? "good" : "bad")
    : "–";
const taskRow = (key) => run?.cases.find((c) => c.key === key);
const task = (key) => state.tasks.find((c) => c.key === key);
const btn = (act, label, extra = "", value = "") =>
  `<button data-act="${act}" data-val="${esc(value)}" class="${extra}">${label}</button>`;
const dot = (yes) => `<i class="light ${yes ? "on" : ""}" aria-hidden="true"></i>`;
const el = (key, html) => {
  if ($(key).innerHTML !== html) $(key).innerHTML = html;
};
function toast(text) {
  $("toast").textContent = text;
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("toast").hidden = true), 4000);
}
async function api(path, options) {
  const res = await fetch("/api/" + path, options);
  if (!res.ok) {
    const j = await res.json().catch(() => ({}));
    throw Error(typeof j.detail === "string" ? j.detail : "요청을 처리하지 못했습니다.");
  }
  return res.json();
}
function fleet() {
  const n = state.nodes.filter((x) => x.ready).length;
  el("fleet", `${dot(state.ready)}<span>연결 <b>${n} / 3</b></span>${icon("down")}`);
  el(
    "agents",
    state.nodes
      .map((node) => {
        const r = node.role;
        return `<button class="agent ${r}" data-act="fleet" title="${node.ready ? "모델 준비 완료" : "연결 대기"}">
      <span class="glyph">${icon(r)}</span><div><b>${labels[r]}<em>${esc(state.labels?.[r] || "")}</em></b>
      <small>${esc(names[node.model] || node.model)}</small></div>${dot(node.ready)}</button>`;
      })
      .join(""),
  );
  $("version").textContent = state.suite;
  $("create").disabled = !!state.current;
  $("export").disabled = !run || !run.cases.length;
}
function metricsPanel(m) {
  const a = m.initial,
    b = m.final,
    real = run.mode === "live";
  const segs = run.cases
    .map(
      (row) =>
        `<i class="${row.first.passed ? "solved" : row.final.passed ? "repaired" : ""}" title="${esc(row.title)}"></i>`,
    )
    .join("");
  const extra = m.gain_pp > 0 ? "+" + f(m.gain_pp) : f(m.gain_pp);
  const change = (val, base, fmt) =>
    `<div class="dual"><i style="--pct:${Math.min(100, Math.round((100 * base) / (val || 1)))}%"></i>최초 ${fmt(base)}</div>`;
  return `<section class="metrics" aria-label="수정 전후 비교">
    <article class="panel metric compare">
      <h2>과제 통과율</h2>
      <div class="numbers"><b class="before">${f(a.pass_pct)}%</b>${icon("arrow")}<b>${f(b.pass_pct)}%</b>${badge(extra + "%p", m.gain_pp ? "good" : "")}</div>
      <div class="segments" aria-hidden="true">${segs}</div>
      <div class="legend"><span style="--color:var(--blue)">첫 통과 ${a.passed}</span><span style="--color:#1bad94">수정 통과 ${m.recovered}</span><span style="--color:#dae1ed">미통과 ${b.tasks - b.passed}</span></div>
    </article>
    <article class="panel metric">
      <h3>${icon("eval")} 고정 테스트</h3><div class="numbers"><b>${b.tests_passed}</b><small>/ ${b.tests}개</small></div>
      <div class="dual"><i class="green" style="--pct:${Math.round((100 * b.tests_passed) / b.tests)}%"></i>${f((100 * b.tests_passed) / b.tests)}% 통과</div>
      <p class="desc">최초 ${a.tests_passed}개 · 수정 요청 ${m.retries}회</p>
    </article>
    <article class="panel metric">
      <h3>${icon("timer")} 과제당 시간 중앙값</h3><div class="numbers"><b>${ms(b.median_ms)}</b></div>
      ${change(b.median_ms, a.median_ms, ms)}
      <p class="desc">${run.duration_ms != null ? "전체 실행 " + ms(run.duration_ms) : "완료한 과제 기준"}</p>
    </article>
    <article class="panel metric">
      <h3>${icon("tokens")} 과제당 평균 토큰</h3><div class="numbers"><b>${real ? f(b.avg_tokens) : "–"}</b><small>${real ? "토큰" : "모델 미사용"}</small></div>
      ${real ? change(b.avg_tokens, a.avg_tokens, f) : ""}
      <p class="desc">${real ? `수정 비용 합계 +${f(m.extra_tokens)}토큰` : "예시 응답으로 절차만 검증"}</p>
    </article>
  </section>`;
}
function taskTable() {
  const heads = `<div class="case-grid list-head"><span>과제</span><span>최초</span><span>최종</span><span class="elapsed">시간</span><span></span></div>`;
  const keys = run.keys.filter(
    (k) =>
      filter === "all" ||
      (filter === "retry" ? taskRow(k)?.repaired : taskRow(k) && !taskRow(k).final.passed),
  );
  if (keys.length && !keys.includes(focusKey)) focusKey = keys[0];
  const rows = keys
    .map((key) => {
      const r = taskRow(key);
      const active = !r && run.spans.some((s) => s.task === key) && run.status === "running";
      return `<button class="case-grid ${focusKey === key ? "sel" : ""}" data-act="case" data-val="${esc(key)}" aria-pressed="${focusKey === key}">
      <span><i>${String(run.keys.indexOf(key) + 1).padStart(2, "0")}</i>${esc(task(key)?.title || key)}</span>
      <span>${r ? score(r.first) : active ? badge("실행", "live") : "–"}</span><span>${score(r?.final)}</span><span class="elapsed">${ms(r?.final?.wall_ms)}</span><span class="go">${icon("go")}</span></button>`;
    })
    .join("");
  return `<section class="panel list"><div class="between"><h2>과제별 결과 <span class="count">${keys.length}</span></h2>
    <div class="filter">${[
      ["all", "전체"],
      ["retry", "재시도"],
      ["fail", "미통과"],
    ]
      .map(([v, s]) => btn("filter", s, v === filter ? "sel" : "", v))
      .join("")}</div>
    </div>${heads}${rows || '<div class="empty slim">조건에 맞는 과제가 없습니다.</div>'}</section>`;
}
function timeline() {
  const spans = run.spans.filter((s) => s.task === focusKey && s.phase !== "summary");
  if (!spans.length) return '<div class="empty slim">해당 과제의 실행을 기다리고 있습니다.</div>';
  const start = spans[0].start_ms;
  const end = Math.max(1, ...spans.map((s) => s.start_ms - start + (s.duration_ms ?? 1)));
  const chosen =
    spans.find((s) => s.id === spanId) ||
    spans.find((s) => s.phase === "repair") ||
    spans.find((s) => s.phase === "build") ||
    spans[0];
  const ticks = Array.from(
    { length: 5 },
    (_, i) => `<span>${i === 0 ? "0" : ms(Math.round((i * end) / 4))}</span>`,
  ).join("");
  const rows = spans
    .map((s) => {
      const text = s.duration_ms == null ? (s.status === "error" ? "중단" : "진행 중") : ms(s.duration_ms);
      const width = Math.min(100, Math.max(0.75, (100 * (s.duration_ms ?? 0)) / end));
      const left = Math.min(100 - width, (100 * (s.start_ms - start)) / end);
      return `<div class="t-title ${s.agent}">${icon(s.agent)} ${title[s.phase]}</div><div class="t-plot">
      <button class="bar ${s.agent} ${s.id === chosen.id ? "chosen" : ""} ${s.status === "running" ? "pending" : ""}" style="--left:${left}%;--width:${width}%"
        data-act="span" data-val="${esc(s.id)}" aria-label="${labels[s.agent]} ${title[s.phase]} ${text}" title="${title[s.phase]} · ${text}"></button>
      </div><div class="t-dur">${text}</div>`;
    })
    .join("");
  return `<div class="between"><span class="small-label">단계별 소요 시간</span><span class="small">${spans.length}단계 · 병렬 구간 포함</span></div>
    <div class="timeline"><span></span><div class="t-tick">${ticks}</div><span></span>${rows}</div>
    <div class="note"><b class="${chosen.agent}"><span class="spot"></span> ${labels[chosen.agent]} · ${title[chosen.phase]}</b> &nbsp; ${esc(chosen.model)}
     <div class="trace-info"><span>시작 +${ms(chosen.start_ms - start)}</span><span>소요 ${ms(chosen.duration_ms)}</span>${chosen.agent === "eval" ? `<span>${chosen.correct ?? "–"} / ${chosen.tests ?? "–"} 통과</span>` : `<span>입력 ${f(chosen.input)} · 출력 ${f(chosen.output)} 토큰</span>`}</div>
     ${chosen.inference_ms ? `<div class="trace-info"><span>로딩 ${ms(chosen.load_ms)}</span><span>생성 ${ms(chosen.inference_ms)}</span><span>${f((1000 * chosen.output) / chosen.inference_ms)} 토큰/초</span></div>` : ""}
     ${chosen.warning ? `<p>검증 의견 미수집 · ${esc(chosen.warning)}</p>` : ""}
     <div class="trace-info"><code>span ${esc(chosen.id)}</code></div>
    </div>`;
}
function detail() {
  const r = taskRow(focusKey),
    t = task(focusKey);
  const tabs = [
    ["timeline", "실행 흐름"],
    ["code", "코드 비교"],
    ["checks", "테스트"],
    ["review", "리뷰"],
  ];
  let body;
  if (tab === "timeline") body = timeline();
  else if (!r) body = '<div class="empty slim">과제 완료 후 확인할 수 있습니다.</div>';
  else if (tab === "code") {
    body = `<div class="stack">${(r.repaired ? ["first", "final"] : ["first"])
      .map(
        (v) => `<div class="minibox">
      <div class="between"><b>${v === "first" ? "최초 답안" : "수정 답안"} &nbsp; ${score(r[v])}</b>${btn("copy", icon("copy") + "복사", "link", v)}</div>
      <pre class="code"><em>def</em> ${esc(r.signature)}:\n    <em>return</em> ${esc(r[v].expression)}</pre></div>`,
      )
      .join("")}</div>
      <div class="note">${r.repaired ? (r.first.expression === r.final.expression ? "수정을 요청했지만 같은 답안이 돌아왔습니다." : "첫 실패 사례를 개발 에이전트에게 전달한 뒤 같은 고정 테스트를 적용했습니다.") : "첫 답안이 고정 테스트를 모두 통과해 수정하지 않았습니다."} 생성된 코드는 검토 후 사용하세요.</div>`;
  } else if (tab === "checks") {
    function check(c, i, first) {
      return `<details class="test" ${c.passed && first?.passed ? "" : "open"}><summary>${i} &nbsp; ${first ? score(first) + " " + icon("arrow") + " " : ""}${score(c)}</summary>
      <pre>입력  ${esc(JSON.stringify(c.args))}\n기대  ${esc(JSON.stringify(c.expected))}${first ? `\n최초  ${esc(first.diagnostic || first.error || JSON.stringify(first.actual))}` : ""}\n최종  ${esc(c.diagnostic || c.error || JSON.stringify(c.actual))}</pre></details>`;
    }
    body = `<div class="stack"><div class="between"><b>고정 테스트</b><small>${r.final.correct} / ${r.total ?? r.final.total} 통과</small></div>
      <div class="minibox">${r.final.tests.map((c, i) => check(c, "#" + (i + 1), r.first.tests[i])).join("")}</div>
      <h3>검증 에이전트 제안 <small>점수 제외</small></h3>
      ${r.final.exploratory ? `<div class="minibox">${check(r.final.exploratory, "추가 사례")}</div>` : '<p class="small">유효한 추가 사례가 없습니다.</p>'}
      </div>`;
  } else {
    body = `<div class="text-block"><h3>과제 조건</h3><p>${esc(r.spec)}</p></div>
      <div class="text-block"><h3>팀장 계획</h3><p>${esc(r.plan.approach)} ${esc(r.plan.boundary)}</p></div>
      <div class="text-block"><h3>테스트 설계</h3><p>${esc(r.design.reason)}</p></div>
      <div class="text-block"><h3>첫 답안 리뷰 ${r.review.verdict == null ? badge("의견 없음", "warn") : r.review.verdict ? badge("승인 의견", "good") : badge("수정 의견", "warn")}</h3><p>${esc(r.review.note)}</p></div>
      <div class="note"><div class="between"><b>첫 답안 고정 테스트 · ${r.first.correct} / ${r.first.total}</b>${score(r.first)}</div>
        <p>${r.review.verdict != null && r.review.verdict !== r.first.passed ? "리뷰 의견과 고정 테스트 판정이 다릅니다. " : ""}점수는 고정 테스트 결과로 결정합니다.</p></div>`;
  }
  return `<section class="panel detail" id="detail">
    <div class="dt-head"><div><h2>${esc(t?.title || focusKey)} ${r?.repaired ? badge("재시도 1회", "live") : ""}</h2><code>${esc(t?.signature)}</code></div>
    ${r ? badge(`${r.final.correct} / ${r.final.total} 통과`, r.final.passed ? "good" : "bad") : ""}</div>
    <div class="tabs">${tabs.map(([v, s]) => btn("tab", s, tab === v ? "sel" : "", v)).join("")}</div><div class="tab-body">${body}</div>
  </section>`;
}
function render() {
  fleet();
  el("mode", run ? badge(modeLabel(run), run.mode === "live" ? "live" : "warn") : "");
  const bullet = "<i></i>";
  el(
    "meta",
    run
      ? [
          `<span class="mono">#${esc(run.id.slice(0, 8))}</span>`,
          date(run.created),
          `과제 ${run.keys.length}개`,
          run.status === "done" ? "완료" : run.status === "error" ? "중단" : "실행 중",
        ].join(bullet)
      : "로컬 LLM 세 대의 협업과 자동 수정 효과를 비교합니다.",
  );
  let notices = "";
  if (isArchive(run))
    notices += `<div class="notice archive">${icon("doc")}<span>세 노드에서 같은 조건으로 세 번 평가한 첫 실행입니다. 모델 연결 표시는 현재 상태입니다.</span>${btn("findings", "결과 해설 " + icon("go"), "link")}</div>`;
  if (run?.status === "error")
    notices += `<div class="notice error">${icon("info")} 평가 중단 · ${esc(run.error)}. 완료된 과제만 집계했습니다. ${btn("fleet", "연결 확인", "link")}</div>`;
  const warnings = run?.spans.filter((s) => s.warning).length || 0;
  if (warnings)
    notices +=
      '<div class="notice warn">검증 의견 ' +
      warnings +
      "개를 수집하지 못했습니다. 고정 테스트의 점수는 유지됩니다.</div>";
  if (run?.mode === "fixture")
    notices += `<div class="notice warn">${icon("info")} 미리 작성한 응답으로 실행한 예시입니다. 실제 모델 성능과 분리해 보세요.</div>`;
  if (run?.status === "running") {
    const phases = run.spans.filter((s) => s.status === "running");
    notices += `<div class="notice">${icon("timer")}<b>${run.cases.length} / ${run.keys.length} 완료</b> ${esc(phases.map((s) => `${labels[s.agent]} · ${title[s.phase]}`).join("　") || "다음 단계 준비 중")}</div>`;
  }
  el("notice", notices);
  if (!run) {
    el(
      "report",
      `<div class="empty"><h2>어떤 코드를 검증할까요?</h2><p>GPU 선택부터 일괄 작업 분배까지 10개 과제가 있습니다. 첫 답을 채점하고, 실패한 과제만 한 번 수정합니다.</p>${btn("new", icon("play") + "첫 평가 시작", "btn primary")}</div>`,
    );
    return;
  }
  if (!run.keys.includes(focusKey)) focusKey = run.cases.find((c) => c.repaired)?.key || run.keys[0];
  const prev = document.querySelector(".list")?.scrollTop || 0;
  el(
    "report",
    `${run.metrics ? metricsPanel(run.metrics) : ""}<div class="workspace">${taskTable()}${detail()}</div>` +
      (run.summary
        ? `<section class="panel summary"><div class="between"><h2>팀장 요약</h2>${isArchive(run) ? `<a class="link" href="${archiveRoot}evaluation.pdf" download="harness-lab-evaluation.pdf">${icon("download")} 보고서 PDF</a>` : btn("findings", "결과 해설 " + icon("go"), "link")}</div><small>${run.mode === "live" ? `종합 포함 ${f(run.total_tokens)}토큰` : "예시 응답"}</small>
    <p>${esc(run.summary.conclusion)} ${esc(run.summary.follow_up)}</p></section>`
        : ""),
  );
  const list = document.querySelector(".list");
  if (list) list.scrollTop = prev;
}
function modal(name, body, foot = "") {
  el(
    "modalBody",
    `<div class="modal-top between"><h2 id="modalHead">${name}</h2><button class="close" data-act="close" aria-label="닫기">${icon("x")}</button></div><div class="pad">${body}</div>` +
      (foot ? `<div class="between modal-foot">${foot}</div>` : ""),
  );
  if (!$("modal").open) $("modal").showModal();
}
function newRun() {
  const available = state.ready;
  modal(
    "새 평가",
    `<div class="mode-options">
    <label><strong><input name="mode" type="radio" value="live" ${available ? "checked" : "disabled"}> 모델 실측</strong><small>${available ? "로컬 에이전트 3대 사용" : "세 모델 연결 후 사용 가능"}</small></label>
    <label><strong><input name="mode" type="radio" value="fixture" ${available ? "" : "checked"}> 예시 실행</strong><small>사전 작성 응답 · GPU 불필요</small></label></div>
    <div class="between"><h3>과제 선택</h3>${btn("all", "전체 해제", "link")}</div>
    <div class="choices">${state.tasks.map((t) => `<label class="choice"><input type="checkbox" name="task" value="${esc(t.key)}" checked> ${esc(t.title)}</label>`).join("")}</div>
    <div class="note">첫 답안이 고정 테스트에서 한 번이라도 실패하면 수정을 한 번 요청합니다. 추가 테스트와 리뷰는 참고 자료로 보관합니다.</div><div id="runError" role="alert"></div>`,
    `<span id="count" class="small"></span>${btn("start", icon("play") + "평가 시작", "btn primary")}`,
  );
  count();
}
function count() {
  const keys = [...document.querySelectorAll("[name=task]:checked")].map((c) => c.value);
  $("count").textContent =
    `과제 ${keys.length}개 · 고정 테스트 ${keys.reduce((s, k) => s + task(k).tests, 0)}개`;
  document.querySelector('[data-act="all"]').textContent =
    keys.length === state.tasks.length ? "전체 해제" : "전체 선택";
  document.querySelector('[data-act="start"]').disabled = !keys.length;
  return keys;
}
function listRuns() {
  modal(
    "실행 기록",
    (archive ? [archive, ...state.history.filter((r) => !isArchive(r))] : state.history)
      .map(
        (r) => `<button class="dl-link" data-act="open" data-val="${esc(r.id)}">
    <div><b>${date(r.created)} · ${modeLabel(r)}</b><small>#${esc(r.id.slice(0, 8))} · 과제 ${r.keys.length}개 · ${ms(r.duration_ms)}</small></div>
    ${r.status === "done" ? badge(f(r.metrics.final.pass_pct) + "% 통과", "good") : r.status === "error" ? badge("중단", "bad") : badge("실행 중", "live")}${icon("go")}</button>`,
      )
      .join("") || "<p>실행 기록이 없습니다.</p>",
  );
}
function generationStats() {
  if (!run || run.mode !== "live" || !run.spans.some((s) => s.inference_ms)) return "";
  const entries = ["lead", "coder", "reviewer"]
    .map((role) => {
      const calls = run.spans.filter((s) => s.agent === role && s.status === "done" && s.inference_ms > 0);
      if (!calls.length) return "";
      const total = (k) => calls.reduce((s, item) => s + (item[k] || 0), 0);
      const loaded = run.nodes?.find((n) => n.role === role)?.loaded;
      const atStart = loaded == null ? "" : loaded ? " · 적재됨" : " · 대기";
      return `<div class="speed-row"><div class="between"><span>${labels[role]} · ${calls.length}회</span><b>${f((total("output") * 1000) / total("inference_ms"))} 토큰/초</b></div><small>첫 호출 로딩 ${ms(calls[0].load_ms)}${atStart ? "　/　실행 직전" + atStart : ""}</small></div>`;
    })
    .join("");
  return `<div class="note"><h3>선택한 실행의 생성 속도</h3>${entries}<p>출력 토큰 합계를 생성 시간 합계로 나눈 값입니다. 로딩, 입력 처리, 네트워크 시간은 제외합니다. 모델과 작업이 달라 엔진 간 비교에는 사용할 수 없습니다.</p></div>`;
}
function showFleet() {
  modal(
    "에이전트 연결",
    state.nodes
      .map(
        (
          node,
        ) => `<div class="dl-link ${node.role}"><span class="glyph">${icon(node.role)}</span><div style="flex:1"><b>${labels[node.role]} · ${esc(node.model)}</b>
    <small>${node.ready ? `${esc(node.quant)} · ${esc(node.digest)} · ${node.loaded ? `GPU ${f(node.vram_mib)}MiB` : "모델 대기"}` : "응답을 기다리고 있습니다."}</small></div>${badge(node.ready ? "준비됨" : "미연결", node.ready ? "good" : "")}</div>`,
      )
      .join("") +
      `<div class="note">현재 연결 기준입니다. 각 PC가 자체 GPU에서 한 모델씩 실행합니다. 모델이 대기 상태이면 첫 호출 시 GPU로 불러옵니다.</div>` +
      generationStats(),
  );
}
function showDownloads() {
  const base = isArchive(run) ? archiveRoot : `/api/runs/${esc(run.id)}/files/`;
  const files = [
    ["bundle.zip", "전체 결과 묶음", "최초·수정 코드, 테스트, 아래 보고서를 ZIP으로 저장"],
    ["metrics.csv", "과제별 지표", "통과 여부, 실행 시간, 토큰 수, 재시도"],
    ["traces.jsonl", "추적 로그", "단계별 시작 시각, 소요 시간, 부모 단계, 모델"],
    ["report.json", "전체 실행 기록", "모델 설정, 모든 응답, 채점 결과, 비교 요약"],
  ];
  if (isArchive(run))
    files.unshift(["evaluation.pdf", "실측 보고서", "측정 방법과 성과, 실패한 사례 해설"]);
  modal(
    "결과 내보내기",
    `<p class="small">#${esc(run.id)} · ${modeLabel(run)} · ${run.cases.length}개 과제 완료</p>` +
      files
        .map(
          ([file, name, desc]) =>
            `<a class="dl-link" href="${base}${file}" download="harness-${esc(run.id)}-${file}"><div><b>${name} · ${file.split(".")[1].toUpperCase()}</b><small>${desc}</small></div>${icon("download")}</a>`,
        )
        .join(""),
  );
}
function findings() {
  const m = run.metrics;
  const agreed = run.cases.filter((c) => c.review.verdict === c.first.passed).length;
  const reviewed = run.cases.filter((c) => c.review.verdict != null).length;
  const approved = run.cases.filter((c) => c.review.verdict && !c.first.passed).length;
  const repeated = run.cases.filter((c) => c.repaired && c.first.expression === c.final.expression).length;
  const fixes = run.cases
    .filter((c) => c.repaired)
    .map(
      (c) =>
        `<button class="dl-link" data-act="inspect" data-val="${esc(c.key)}">
      <div><b>${esc(c.title)}</b><small>테스트 ${c.first.correct} → ${c.final.correct} / ${c.tests}개 · ${c.first.expression === c.final.expression ? "동일 코드 반환" : "코드 변경"}</small></div>${score(c.final)}${icon("go")}</button>`,
    )
    .join("");
  modal(
    "결과 해설",
    `<div class="guide">
    <section><h3>수정 요청 ${m.retries}회 중 ${m.recovered}개 과제 통과</h3>
    <p>고정 테스트 ${m.final.tests}개 중 최초 ${m.initial.tests_passed}개, 최종 ${m.final.tests_passed}개를 통과했습니다. ${m.retries ? `${repeated}개 과제에서 수정 요청 후에도 같은 코드가 돌아왔습니다.` : ""}</p></section>
    <section><h3>리뷰와 첫 채점 일치 · ${agreed} / ${reviewed}건</h3>
    <p>검증 모델이 승인한 첫 답안 중 ${approved}개가 고정 테스트에서 실패했습니다. ${reviewed < run.cases.length ? "의견을 받지 못한 건은 일치율 계산에서 제외했습니다." : ""}</p></section>
    ${fixes ? `<section><h3>수정한 과제의 테스트 열기</h3>${fixes}</section>` : ""}
    </div><div class="note">${run.mode === "fixture" ? "미리 작성한 예시 응답입니다." : `${esc(run.prompts)} · 추적 단계 ${run.spans.length}개 · 종합 포함 ${f(run.total_tokens)}토큰`}</div>`,
  );
}
function guide() {
  modal(
    "평가 기준",
    `<div class="guide">
   <section><h3>1. 함께 계획하고 독립적으로 검증합니다.</h3><p>팀장이 과제를 정리합니다. 개발자가 코드를 작성하는 동안 검증자는 별도 예외 사례를 설계하고, 두 결과가 나오면 코드를 리뷰합니다.</p></section>
   <section><h3>2. 같은 답안에서 출발합니다.</h3><p>최초 답과 한 번의 수정 기회를 포함한 최종 답을 비교합니다. 첫 답이 통과하면 그대로 유지합니다. 평가기는 제한된 Python 식만 해석하고, 자동 생성한 테스트는 채점에서 제외합니다.</p></section>
   <section><h3>3. 과제 통과율과 테스트 통과율을 구분합니다.</h3><p>고정 테스트를 모두 맞힌 과제만 통과합니다. 전체 과제 통과율의 차이는 %p로 표시합니다. 처리 중이거나 중단된 실행은 채점이 끝난 과제만 집계합니다.</p></section>
   <section><h3>4. 개선에 든 비용도 계산합니다.</h3><p>과제별 시간은 계획 시작부터 채점 종료까지입니다. 병렬 구간은 한 번만 계산합니다. 과제별 토큰은 입력과 출력의 합계이며, 팀장 최종 요약은 전체 실행에만 포함합니다.</p></section>
   </div>`,
  );
}
function choose(rid) {
  id = rid;
  focusKey = null;
  spanId = null;
  tab = "timeline";
  filter = "all";
  prevRun = null;
  const u = new URL(location.href);
  if (isArchive({ id })) u.searchParams.set("view", "report");
  else u.searchParams.delete("view");
  if (u.href !== location.href) history.replaceState(null, "", u);
}
async function refresh() {
  const ticket = ++fetchId;
  try {
    const fresh = await api("state");
    if (ticket !== fetchId) return;
    if (query.get("share") === "1") fresh.labels = {};
    if (!id)
      choose(
        archive && query.get("view") === "report"
          ? archive.id
          : fresh.current || fresh.history[0]?.id || archive?.id || null,
      );
    const info = fresh.history.find((r) => r.id === id);
    const key = JSON.stringify(info);
    const next = isArchive({ id })
      ? archive
      : id && (!run || run.id !== id || info?.status === "running" || prevRun !== key)
        ? await api("runs/" + id)
        : run;
    if (ticket !== fetchId) return;
    const changed = JSON.stringify([fresh.nodes, fresh.current]);
    state = fresh;
    if (!next || !prevState || next !== run) {
      const old = run;
      run = next;
      if (old?.id === next?.id && old?.status === "running" && run?.status === "done")
        toast("평가를 완료했습니다.");
      render();
    } else if (prevState !== changed) fleet();
    prevState = changed;
    prevRun = key;
    if ($("modal").open && $("modalHead")?.textContent === "에이전트 연결") showFleet();
  } catch (e) {
    el("notice", `<div class="notice error">${icon("info")} 대시보드 연결을 다시 시도하고 있습니다.</div>`);
    prevState = null;
  }
}
async function listen() {
  await refresh();
  setTimeout(listen, state?.current ? 1100 : 5500);
}
document.addEventListener("change", (e) => {
  if (e.target.name === "task") count();
});
document.addEventListener("click", async (ev) => {
  const target = ev.target.closest("[data-act]");
  if (!target || target.disabled || !state) return;
  const { act, val } = target.dataset;
  if (act === "close") $("modal").close();
  if (act === "overview") {
    if (state.history[0]) {
      choose(state.history[0].id);
      await refresh();
    }
  }
  if (act === "history") listRuns();
  if (act === "open") {
    choose(val);
    $("modal").close();
    await refresh();
  }
  if (act === "fleet") showFleet();
  if (act === "guide") guide();
  if (act === "findings" && run?.metrics) findings();
  if (act === "inspect") {
    $("modal").close();
    filter = "all";
    focusKey = val;
    spanId = null;
    tab = "checks";
    render();
    $("detail").scrollIntoView({ block: "start" });
  }
  if (act === "new") newRun();
  if (act === "export" && run) showDownloads();
  if (act === "all") {
    const inputs = [...document.querySelectorAll('[name="task"]')];
    const yes = inputs.some((c) => !c.checked);
    inputs.forEach((c) => (c.checked = yes));
    count();
  }
  if (act === "start") {
    const keys = count();
    if (!keys.length) return;
    target.disabled = true;
    try {
      const res = await api("runs", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Harness": "1" },
        body: JSON.stringify({ mode: document.querySelector("[name=mode]:checked").value, keys }),
      });
      $("modal").close();
      choose(res.id);
      await refresh();
    } catch (e) {
      if ($("runError")) el("runError", `<div class="notice error">${esc(e.message)}</div>`);
      target.disabled = false;
    }
  }
  if (act === "case") {
    focusKey = val;
    spanId = null;
    render();
    if (matchMedia("(max-width:940px)").matches) $("detail").scrollIntoView({ block: "start" });
  }
  if (act === "tab") {
    tab = val;
    render();
  }
  if (act === "filter") {
    filter = val;
    spanId = null;
    render();
  }
  if (act === "span") {
    spanId = val;
    render();
  }
  if (act === "copy") {
    const r = taskRow(focusKey);
    try {
      await navigator.clipboard.writeText(`def ${r.signature}:\n    return ${r[val].expression}\n`);
      toast("코드를 복사했습니다.");
    } catch {
      toast("코드 영역을 선택해 복사하세요.");
    }
  }
});
async function boot() {
  try {
    const reply = await fetch(archiveRoot + "report.json");
    if (reply.ok) {
      const data = await reply.json();
      if (
        data.status === "done" &&
        data.mode === "live" &&
        data.metrics &&
        data.cases?.length === data.keys?.length
      )
        archive = data;
    }
  } catch {
    // Local runs are still usable if the optional public report is absent.
  }
  await listen();
  if (query.get("view") === "report" && !archive)
    toast("공개 보고서를 불러올 수 없어 로컬 기록을 표시합니다.");
}
boot();
