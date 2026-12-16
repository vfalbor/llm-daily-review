// backfill_sentiment.mjs
// Adds hn_sentiment to all apps from 2026-04-06 that lack it.

import Database from 'better-sqlite3';
import path from 'path';
import { fileURLToPath } from 'url';
import { analyzeHNSentiment } from '/home/vfalbor/hnreviewer/src/enricher/hn-sentiment.js';

const __dir = path.dirname(fileURLToPath(import.meta.url));
const DB_PATH = '/home/vfalbor/hnreviewer/data/review.db';

const WEIGHTS = {
  hn_sentiment: 15, novelty: 11, current_relevance: 11, differentiation: 11,
  performance: 10, ease_of_use: 8, ease_of_integration: 8,
  documentation: 7, maturity: 7, community: 7, system_requirements: 5,
};

function computeWeightedTotal(scores) {
  let weightedSum = 0, activeWeightSum = 0;
  for (const [key, weight] of Object.entries(WEIGHTS)) {
    const entry = scores[key];
    if (!entry || entry.score === null || entry.score === undefined) continue;
    weightedSum += entry.score * weight;
    activeWeightSum += weight;
  }
  if (activeWeightSum === 0) return 0;
  return Math.round((weightedSum / activeWeightSum) * 10);
}

function recommendationFromScore(total, scores) {
  const novelty = scores?.novelty?.score ?? 0;
  const diff = scores?.differentiation?.score ?? 0;
  if (diff <= 3) return 'skip';
  if (total >= 78 && novelty >= 7) return 'strong-candidate';
  if (total >= 57) return 'worth-watching';
  return 'niche';
}

const db = new Database(DB_PATH);
const apps = db.prepare(
  "SELECT * FROM tested_apps WHERE tested_at LIKE '2026-04-06%'"
).all();

console.log(`Found ${apps.length} apps to process`);

for (const row of apps) {
  const scores = JSON.parse(row.scores_json || '{}');
  const report = JSON.parse(row.report_json || '{}');

  if (scores.hn_sentiment) {
    console.log(`  SKIP [${row.id}] ${row.title.slice(0,40)} — already has sentiment`);
    continue;
  }

  const hnUrl = report.hn_url;
  if (!hnUrl) {
    console.log(`  SKIP [${row.id}] ${row.title.slice(0,40)} — no hn_url`);
    continue;
  }

  console.log(`  Processing [${row.id}] ${row.title.slice(0,40)}...`);

  try {
    const sentiment = await analyzeHNSentiment({ hn_url: hnUrl, title: row.title, app_type: report.app_type });
    console.log(`    sentiment score: ${sentiment.score}, points: ${sentiment.hn_points}, comments: ${sentiment.comment_count}`);

    if (sentiment.score !== null) {
      scores.hn_sentiment = {
        score: sentiment.score,
        justification: sentiment.justification || `HN sentiment ${sentiment.score}/10 — ${sentiment.positive_signals?.join(', ') || ''}`,
      };
    }

    // Update report enriched section
    if (!report.enriched) report.enriched = {};
    report.enriched.sentiment = sentiment;

    const newTotal = computeWeightedTotal(scores);
    const newRec = recommendationFromScore(newTotal, scores);

    db.prepare(
      'UPDATE tested_apps SET scores_json=?, report_json=?, total_score=?, recommendation=? WHERE id=?'
    ).run(JSON.stringify(scores), JSON.stringify(report), newTotal, newRec, row.id);

    console.log(`    Updated: total ${row.total_score} -> ${newTotal}, rec: ${row.recommendation} -> ${newRec}`);
  } catch (err) {
    console.error(`    ERROR: ${err.message}`);
  }

  // Small delay to respect rate limits
  await new Promise(r => setTimeout(r, 2000));
}

console.log('Done');
