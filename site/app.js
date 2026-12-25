"use strict";

const $ = (id) => document.getElementById(id);
const statusNames = {
  improved: "有改善", failed: "未达标", baseline_ok: "基线已达标",
  pending: "待验证", error: "运行异常",
};
const modeNames = { auto: "自动页面分割", osd: "自动分割 + 方向检测", block: "固定文本块" };
const escapeHtml = (value) => String(value).replace(/[&<>"']/g, (char) => (
  { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]
));
const percent = (value) => `${(100 * value).toFixed(1)}%`;
const badge = (status) => `<span class="badge ${status}">${statusNames[status]}</span>`;
const fmt = new Intl.NumberFormat("zh-CN");
const cards = $("cards");
let filter = "all";
let cases = [];
let report;
let methods;

function viewFor(item) {
  return report.results[item.id];
}

function candidateLabel(item) {
  return methods.get(viewFor(item).matches[0].method);
}

function card(item) {
  const result = viewFor(item);
  const summary = {
    improved: "达到本轮改善判据", failed: "候选未通过本轮阈值",
    baseline_ok: "当前基线已通过本轮阈值", pending: "尚未运行专项实验", error: "保留异常实验记录",
  };
  const evidence = item.fixture && result.candidate
    ? `${escapeHtml(candidateLabel(item))} · CER ${percent(result.candidate.cer)}`
    : summary[result.status];
  return `<article class="case">
    <div class="case-top"><span class="case-meta">${escapeHtml(item.id)} / ${escapeHtml(item.category)}</span>${badge(result.status)}</div>
    <h3>${escapeHtml(item.title)}</h3>
    <p>${escapeHtml(item.failure)}</p>
    <div class="case-bottom"><small>${evidence}</small><button type="button" data-case="${item.id}" aria-label="查看${escapeHtml(item.title)}">查看详情 ↗</button></div>
  </article>`;
}

function renderCards() {
  const query = $("search").value.trim().toLowerCase();
  const mode = $("sort").value;
  const filtered = cases.filter((item) => {
    const result = viewFor(item);
    const text = [item.id, item.title, item.need, item.failure, item.category, item.source, candidateLabel(item), item.pending].join(" ").toLowerCase();
    return (filter === "all" || result.status === filter) && text.includes(query);
  });
  filtered.sort((left, right) => {
    if (mode === "match") return viewFor(right).matches[0].score - viewFor(left).matches[0].score || left.id.localeCompare(right.id);
    if (mode === "new") return right.date.localeCompare(left.date) || left.id.localeCompare(right.id);
    return left.id.localeCompare(right.id);
  });
  $("count").textContent = `显示 ${filtered.length} / ${cases.length} 条案例`;
  cards.innerHTML = filtered.length ? filtered.map(card).join("") : '<p class="empty">没有匹配的案例。可清空搜索或更改筛选条件。</p>';
}

function metricRow(label, metric) {
  const row = metric
    ? `<td>${percent(metric.cer)}</td><td>${metric.median_s.toFixed(2)} s</td><td>${metric.peak_mib.toFixed(1)} MiB</td>`
    : '<td colspan="3">运行未完成</td>';
  return `<tr><th scope="row">${label}</th>${row}</tr>`;
}

function showDetail(item) {
  const result = viewFor(item);
  const top = result.matches[0];
  const official = escapeHtml(item.source);
  const explanation = {
    improved: "候选达到本轮改善判据。结果仅适用于下列代理样本。",
    failed: "候选仍未达到至少一项验收阈值。失败样本保留在报告中。",
    baseline_ok: "当前基线在这些代理样本上已达标，或候选未带来约定幅度的改善。",
    error: "运行出现错误或超时，样本和错误信息已保留。",
  };
  const samples = item.fixture ? result.records.candidate.map((sample, index) => {
    const base = result.records.baseline[index];
    return `<h3>样本 ${index + 1}</h3>
      <p>参考文字</p><pre>${escapeHtml(sample.reference)}</pre>
      <p>基线输出</p><pre>${escapeHtml(base.error || base.recognized || "空输出")}</pre>
      <p>候选输出</p><pre>${escapeHtml(sample.error || sample.recognized || "空输出")}</pre>`;
  }).join("") : "";
  const outcome = item.fixture ? `
    <h3>实测结果</h3><p>${explanation[result.status]}</p>
    <table><thead><tr><th scope="col">方案</th><th scope="col">字符错误率</th><th scope="col">中位耗时</th><th scope="col">峰值 RSS</th></tr></thead>
    <tbody>${metricRow("基线", result.baseline)}${metricRow("候选", result.candidate)}</tbody></table>
    <p>基线配置为${modeNames[result.baseline_method]}。每种方案测 3 张图。</p>
    <h3>实验范围</h3><p>${escapeHtml(item.scope)}</p>
    <figure><img src="fixtures/${item.id}-preview.png" alt="${escapeHtml(item.title)}的实验样本"><figcaption>合成样本预览</figcaption></figure>
    <details class="samples"><summary>查看参考文本和两组识别输出</summary>${samples}</details>` : `
    <h3>待验证方案</h3><p>${escapeHtml(item.pending)}</p><p>专项基准尚未运行。</p>`;
  $("detail-body").innerHTML = `
    <div class="case-top"><span class="case-meta">${item.id} / ${escapeHtml(item.date)}</span>${badge(result.status)}</div>
    <h2 id="detail-title">${escapeHtml(item.title)}</h2>
    <a href="${official}" target="_blank" rel="noopener noreferrer">历史 GitHub issue ↗</a>
    <h3>历史需求</h3><p>${escapeHtml(item.need)}</p>
    <h3>报告的失败条件</h3><p>${escapeHtml(item.failure)}</p>
    <h3>${item.fixture ? "候选技术" : "模型匹配参考"}</h3><p>${escapeHtml(candidateLabel(item))} · 余弦相似度 ${top.score.toFixed(3)}</p>
    ${outcome}`;
  $("detail").showModal();
}

function renderComparison() {
  const comparison = report.comparison;
  if (!comparison) {
    $("comparison").innerHTML = '<p class="empty">有计划内的实验运行异常，本轮暂不汇总随机对照。请查看单条结果和实验报告。</p>';
    return;
  }
  const { k, eligible, top_hits: hits, random_expected_hits: expected } = comparison;
  const description = hits > expected ? "本轮前五的改善数高于随机组均值。" :
    hits < expected ? "本轮前五的改善数低于随机组均值。" : "本轮前五的改善数与随机组均值相同。";
  const bar = (label, value, display) => `<div class="bar-row"><strong>${label}</strong><span class="track" aria-hidden="true"><i style="width:${value * 100 / k}%"></i></span><span>${display} / ${k}</span></div>`;
  $("comparison").innerHTML = `<div class="comparison-box">
    <div class="bars">${bar("模型前五", hits, hits)}${bar("随机组均值", expected, expected.toFixed(2))}</div>
    <p>${description} ${eligible} 条可测案例中共有 ${comparison.improved} 条改善。枚举 ${fmt.format(comparison.random_groups)} 个随机组，其中 ${percent(comparison.p_at_least_top)} 的组达到或超过模型成绩。本轮样本较小，独立测试尚未进行。</p>
  </div>`;
}

async function json(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${url}: ${response.status}`);
  return response.json();
}

async function main() {
  [cases, report] = await Promise.all([json("cases.json"), json("report.json")]);
  methods = new Map(report.methods.map((method) => [method.id, method.name]));
  const statuses = Object.values(report.results).map((result) => result.status);
  $("total").textContent = cases.length;
  $("tested").textContent = statuses.filter((status) => !["pending", "error"].includes(status)).length;
  $("improvements").textContent = statuses.filter((status) => status === "improved").length;
  $("pending").textContent = statuses.filter((status) => status === "pending").length;
  $("build-date").textContent = `实验日期 ${report.generated_at.slice(0, 10)} UTC`;
  if (report.workflow_url) $("run-link").href = report.workflow_url;
  document.querySelector('[data-filter="error"]').hidden = !statuses.includes("error");
  renderCards();
  renderComparison();
}

$("search").addEventListener("input", renderCards);
$("sort").addEventListener("change", renderCards);
document.querySelectorAll("[data-filter]").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll("[data-filter]").forEach((item) => item.setAttribute("aria-pressed", "false"));
    button.setAttribute("aria-pressed", "true");
    filter = button.dataset.filter;
    renderCards();
  });
});
cards.addEventListener("click", (event) => {
  const button = event.target.closest("[data-case]");
  if (button) showDetail(cases.find((item) => item.id === button.dataset.case));
});
main().catch((error) => {
  console.error(error);
  $("count").textContent = "案例加载失败。可以刷新重试或访问 GitHub 仓库。";
  $("comparison").textContent = "实验报告暂时无法读取。";
});
