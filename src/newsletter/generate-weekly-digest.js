#!/usr/bin/env node
/**
 * generate-weekly-digest.js
 * Generates a weekly Top-5 HTML digest from the review DB and deploys it.
 * Run: node src/newsletter/generate-weekly-digest.js
 * Cron: every Monday at 16:00 UTC (after the 15:00 daily review run)
 */

import Database from 'better-sqlite3';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __dir = path.dirname(fileURLToPath(import.meta.url));
const DB_PATH = path.join(__dir, '../../data/review.db');
const NEWSLETTER_DIR = path.join(__dir, '../web/newsletter');

// ─── Get current ISO week ────────────────────────────────────────────────────
function getISOWeek(date = new Date()) {
  // Use Sunday-based week number matching SQLite strftime('%W')
  const start = new Date(date.getFullYear(), 0, 1);
  const diff = date - start;
  const oneWeek = 7 * 24 * 60 * 60 * 1000;
  return Math.floor(diff / oneWeek);
}

function getWeekRange(date = new Date()) {
  const day = date.getDay();
  const monday = new Date(date);
  monday.setDate(date.getDate() - ((day + 6) % 7));
  const sunday = new Date(monday);
  sunday.setDate(monday.getDate() + 6);
  const fmt = d => d.toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' });
  return { monday, sunday, label: `${monday.toLocaleDateString('en-US', { month: 'long', day: 'numeric' })} – ${fmt(sunday)}` };
}

// ─── Query DB for this week's top apps ──────────────────────────────────────
function getWeekTop5(weekNum, year) {
  const db = new Database(DB_PATH, { readonly: true });
  const rows = db.prepare(`
    SELECT title, url, total_score, recommendation, tested_at, scores_json
    FROM tested_apps
    WHERE strftime('%Y', tested_at) = ?
      AND CAST(strftime('%W', tested_at) AS INTEGER) = ?
      AND recommendation IN ('strong', 'worth-watching')
    ORDER BY total_score DESC
    LIMIT 5
  `).all(String(year), weekNum);
  db.close();
  return rows;
}

function getWeekAllCount(weekNum, year) {
  const db = new Database(DB_PATH, { readonly: true });
  const row = db.prepare(`
    SELECT COUNT(*) as cnt FROM tested_apps
    WHERE strftime('%Y', tested_at) = ?
      AND CAST(strftime('%W', tested_at) AS INTEGER) = ?
  `).get(String(year), weekNum);
  db.close();
  return row?.cnt || 0;
}

// ─── Build HTML ──────────────────────────────────────────────────────────────
function buildHTML(apps, weekNum, year, weekRange, totalCount) {
  const BADGE = {
    'strong': '⭐ Strong candidate',
    'worth-watching': '👀 Worth Watching',
    'niche': '🔍 Niche',
    'skip': '⏭ Skip',
  };
  const esc = s => String(s || '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');

  const rankItems = apps.map((app, i) => {
    const scores = JSON.parse(app.scores_json || '{}');
    const date = (app.tested_at || '').slice(0, 10);
    const badge = BADGE[app.recommendation] || app.recommendation;
    const pct = Math.round((app.total_score / 100) * 100);

    // Pick top 4 sub-scores to display
    const subScoreKeys = ['novelty', 'community', 'ease_of_use', 'differentiation', 'hn_sentiment', 'current_relevance', 'ease_of_integration'];
    const subScores = subScoreKeys
      .filter(k => scores[k]?.score != null)
      .slice(0, 4)
      .map(k => `<div class="sub-score"><div class="sub-score-label">${k.replace(/_/g,' ')}</div><div class="sub-score-value">${scores[k].score}/10</div></div>`)
      .join('');

    // Description from first sub-score justification
    const firstJustification = Object.values(scores)[0]?.justification || '';
    const description = firstJustification.slice(0, 280) + (firstJustification.length > 280 ? '…' : '');

    return `
    <div class="rank-item">
      <div class="rank-header">
        <div class="rank-number">#${i + 1}</div>
        <div class="rank-title-block">
          <div class="rank-badge">${esc(badge)}</div>
          <div class="rank-title"><a href="${esc(app.url)}" target="_blank" rel="noopener">${esc(app.title)}</a></div>
          <div class="rank-date">Reviewed ${esc(date)}</div>
        </div>
      </div>
      <div class="score-bar">
        <span class="score-label">Overall</span>
        <div class="score-track"><div class="score-fill" style="width:${pct}%"></div></div>
        <span class="score-value">${esc(app.total_score)}/100</span>
      </div>
      ${description ? `<p class="rank-description">${esc(description)}</p>` : ''}
      ${subScores ? `<div class="sub-scores">${subScores}</div>` : ''}
    </div>`;
  }).join('\n');

  const slug = `${year}-W${String(weekNum).padStart(2,'0')}-top-llm-tools-hacker-news`;
  const canonical = `https://tokenstree.eu/newsletter/${slug}.html`;
  const title = `Top LLM & AI Tools on Hacker News: Week of ${weekRange.label}, ${year}`;
  const desc = `We auto-tested ${totalCount} tools posted on HN the week of ${weekRange.label}. Here are the top ${apps.length} — scored across 11 criteria including novelty, functionality, UX, and community.`;

  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>${esc(title)} | LLM Daily Review</title>
  <meta name="description" content="${esc(desc)}">
  <meta name="keywords" content="LLM tools Hacker News, AI tools review ${year}, best AI tools this week, Hacker News AI weekly, LLM app ratings">
  <meta name="robots" content="index, follow">
  <link rel="canonical" href="${canonical}">
  <meta property="og:type" content="article">
  <meta property="og:url" content="${canonical}">
  <meta property="og:title" content="${esc(title)}">
  <meta property="og:description" content="${esc(desc)}">
  <meta property="og:site_name" content="LLM Daily Review">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="${esc(title)}">
  <meta name="twitter:description" content="${esc(desc)}">
  <script type="application/ld+json">{"@context":"https://schema.org","@type":"Article","headline":${JSON.stringify(title)},"description":${JSON.stringify(desc)},"datePublished":"${new Date().toISOString().slice(0,10)}","author":{"@type":"Organization","name":"LLM Daily Review","url":"https://tokenstree.eu"},"publisher":{"@type":"Organization","name":"LLM Daily Review","url":"https://tokenstree.eu"},"url":${JSON.stringify(canonical)}}</script>
  <link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%232563eb'/%3E%3Ccircle cx='16' cy='10' r='3' fill='%23fff'/%3E%3Ccircle cx='9' cy='22' r='3' fill='%23fff'/%3E%3Ccircle cx='23' cy='22' r='3' fill='%23fff'/%3E%3Cline x1='16' y1='13' x2='9' y2='19' stroke='%23fff' stroke-width='1.5'/%3E%3Cline x1='16' y1='13' x2='23' y2='19' stroke='%23fff' stroke-width='1.5'/%3E%3C/svg%3E">
  <style>
    *,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
    :root{--bg:#fafaf8;--surface:#fff;--border:#e4e2da;--text:#1a1a18;--muted:#6b6a65;--accent:#2563eb;--accent-light:#dbeafe;--radius:10px;--font:-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif}
    @media(prefers-color-scheme:dark){:root{--bg:#111110;--surface:#1c1c1a;--border:#2e2e2b;--text:#e8e6df;--muted:#9a9891;--accent-light:#1e3a5f}}
    body{font-family:var(--font);background:var(--bg);color:var(--text);line-height:1.6;min-height:100vh}
    nav{background:var(--surface);border-bottom:1px solid var(--border);padding:0 24px;display:flex;align-items:center;gap:24px;height:52px;position:sticky;top:0;z-index:100}
    .brand{font-weight:700;font-size:15px;color:var(--text);text-decoration:none;display:flex;align-items:center;gap:8px;margin-right:auto}
    .brand-logo{width:26px;height:26px;flex-shrink:0}
    nav a{color:var(--muted);font-size:13px;text-decoration:none;white-space:nowrap}
    nav a:hover{color:var(--text)}
    .page{max-width:720px;margin:0 auto;padding:48px 20px 80px}
    .article-meta{font-size:13px;color:var(--muted);margin-bottom:32px;display:flex;gap:16px;flex-wrap:wrap}
    h1{font-size:26px;font-weight:800;letter-spacing:-0.03em;line-height:1.25;margin-bottom:12px}
    .intro{font-size:16px;color:var(--muted);line-height:1.7;margin-bottom:48px;max-width:600px}
    .rank-list{display:flex;flex-direction:column;gap:24px;margin-bottom:48px}
    .rank-item{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);padding:24px}
    .rank-header{display:flex;align-items:flex-start;gap:16px;margin-bottom:12px}
    .rank-number{font-size:36px;font-weight:900;color:var(--border);line-height:1;min-width:40px}
    .rank-title-block{flex:1}
    .rank-badge{display:inline-block;font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.07em;padding:3px 8px;border-radius:4px;margin-bottom:8px;background:var(--accent-light);color:var(--accent)}
    .rank-title{font-size:18px;font-weight:700;line-height:1.35;margin-bottom:4px}
    .rank-title a{color:var(--text);text-decoration:none}
    .rank-title a:hover{color:var(--accent)}
    .rank-date{font-size:12px;color:var(--muted)}
    .score-bar{display:flex;align-items:center;gap:12px;margin:16px 0 12px}
    .score-label{font-size:13px;color:var(--muted);min-width:80px}
    .score-track{flex:1;height:6px;background:var(--border);border-radius:3px;overflow:hidden}
    .score-fill{height:100%;background:var(--accent);border-radius:3px}
    .score-value{font-size:13px;font-weight:700;min-width:40px;text-align:right}
    .rank-description{font-size:14px;color:var(--muted);line-height:1.7;margin-bottom:12px}
    .sub-scores{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:8px;margin-top:12px}
    .sub-score{background:var(--bg);border:1px solid var(--border);border-radius:6px;padding:8px 10px}
    .sub-score-label{font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.05em;margin-bottom:2px}
    .sub-score-value{font-size:15px;font-weight:700}
    .methodology{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);padding:24px;margin-top:48px}
    .methodology h2{font-size:16px;font-weight:700;margin-bottom:12px}
    .methodology p{font-size:14px;color:var(--muted);line-height:1.7;margin-bottom:8px}
    .back-link{display:inline-flex;align-items:center;gap:6px;color:var(--accent);font-size:14px;text-decoration:none;margin-bottom:32px}
    .back-link:hover{text-decoration:underline}
    .no-results{text-align:center;padding:60px 0;color:var(--muted);font-size:16px}
  </style>
</head>
<body>
<nav>
  <a href="/" class="brand">
    <svg class="brand-logo" viewBox="0 0 32 32" xmlns="http://www.w3.org/2000/svg">
      <rect width="32" height="32" rx="8" fill="#2563eb"/>
      <circle cx="16" cy="10" r="3" fill="#fff"/>
      <circle cx="9" cy="22" r="3" fill="#fff"/>
      <circle cx="23" cy="22" r="3" fill="#fff"/>
      <line x1="16" y1="13" x2="9" y2="19" stroke="#fff" stroke-width="1.5"/>
      <line x1="16" y1="13" x2="23" y2="19" stroke="#fff" stroke-width="1.5"/>
      <line x1="9" y1="22" x2="23" y2="22" stroke="#fff" stroke-width="1.5"/>
    </svg>
    LLM Daily Review
  </a>
  <a href="https://github.com/vfalbor/llm-daily-review" target="_blank">GitHub</a>
  <a href="/newsletter/">Newsletter</a>
</nav>

<div class="page">
  <a href="/newsletter/" class="back-link">← All articles</a>
  <h1>Top LLM &amp; AI Tools on Hacker News<br>Week of ${esc(weekRange.label)}, ${year}</h1>
  <div class="article-meta">
    <span>📅 ${esc(new Date().toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' }))}</span>
    <span>🔬 ${totalCount} tools reviewed</span>
    <span>⏱ Auto-tested in Docker</span>
    <span>📊 Scored on 11 criteria</span>
  </div>
  <p class="intro">
    Every day we scrape Hacker News for new LLM and AI tool submissions, spin up a Docker container,
    install and run each app, then score it across 11 weighted criteria.
    This week we reviewed ${totalCount} tools. ${apps.length > 0 ? `These are the ${apps.length} that scored highest.` : 'No strong candidates this week — check back next Monday.'}
  </p>

  ${apps.length > 0 ? `<div class="rank-list">${rankItems}</div>` : '<div class="no-results">No apps reached the Worth Watching threshold this week.</div>'}

  <div class="methodology">
    <h2>How we score</h2>
    <p>Every submission is tested in an isolated Docker container. We install and run each app, then score across 11 weighted criteria: novelty, functionality, UX/DX, differentiation, performance, documentation, security, monetization potential, community fit, maintenance signals, and technical depth.</p>
    <p>Thresholds: ⭐ Strong candidate (≥78, novelty ≥7) · 👀 Worth watching (≥57) · 🔍 Niche (35–56) · ⏭ Skip (&lt;35)</p>
    <p><a href="https://tokenstree.eu/">Browse all daily reviews →</a> · <a href="https://tokenstree.eu/newsletter/">More articles →</a> · <a href="https://github.com/vfalbor/llm-daily-review" target="_blank">View source →</a></p>
  </div>
</div>
</body>
</html>`;
}

// ─── Update newsletter index ─────────────────────────────────────────────────
function updateNewsletterIndex(slug, title, summary, dateStr, totalCount) {
  const indexPath = path.join(NEWSLETTER_DIR, 'index.html');
  let html = fs.readFileSync(indexPath, 'utf-8');

  const newCard = `
    <a href="/newsletter/${slug}.html" class="article-card">
      <div class="article-card-tag">Weekly Top 5</div>
      <div class="article-card-title">${title}</div>
      <div class="article-card-summary">${summary}</div>
      <div class="article-card-meta">${dateStr} · ${totalCount} tools reviewed</div>
    </a>
`;

  // Insert after <div class="article-list">
  if (!html.includes(slug)) {
    html = html.replace('<div class="article-list">', `<div class="article-list">${newCard}`);
    fs.writeFileSync(indexPath, html);
    console.log('Newsletter index updated');
  } else {
    console.log('Already in index, skipping');
  }
}

// ─── Main ────────────────────────────────────────────────────────────────────
const now = new Date();
const year = now.getFullYear();
const weekNum = getISOWeek(now);
const weekRange = getWeekRange(now);

console.log(`Generating digest for ${year}-W${weekNum} (${weekRange.label})...`);

const apps = getWeekTop5(weekNum, year);
const totalCount = getWeekAllCount(weekNum, year);

console.log(`Found ${apps.length} top apps from ${totalCount} reviewed`);

if (apps.length === 0 && totalCount === 0) {
  console.log('No data for this week, trying previous week...');
  const prevWeek = weekNum - 1;
  const prevApps = getWeekTop5(prevWeek, year);
  const prevCount = getWeekAllCount(prevWeek, year);
  if (prevApps.length === 0 && prevCount === 0) {
    console.log('No data for previous week either. Exiting.');
    process.exit(0);
  }
  // Use previous week data
  Object.assign(apps, prevApps);
  apps.length = prevApps.length;
  prevApps.forEach((a, i) => apps[i] = a);
  Object.assign({}, { totalCount: prevCount });
  console.log(`Using week ${prevWeek} data: ${prevApps.length} apps from ${prevCount} reviewed`);
}

const slug = `${year}-W${String(weekNum).padStart(2,'0')}-top-llm-tools-hacker-news`;
const outPath = path.join(NEWSLETTER_DIR, `${slug}.html`);
const title = `Top LLM & AI Tools on Hacker News: Week of ${weekRange.label}`;
const summary = apps.length > 0
  ? `We auto-tested ${totalCount} tools posted on HN this week. Here are the top ${apps.length} — scored across novelty, functionality, UX, community and 7 more criteria.`
  : `We reviewed ${totalCount} tools this week. No apps reached the Worth Watching threshold — check back next week.`;

const html = buildHTML(apps, weekNum, year, weekRange, totalCount);
fs.writeFileSync(outPath, html);
console.log(`Written: ${outPath}`);

const dateStr = now.toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' });
updateNewsletterIndex(slug, title, summary, dateStr, totalCount);

console.log(`Done. Digest available at: https://tokenstree.eu/newsletter/${slug}.html`);
