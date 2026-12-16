// src/scripts/render-today.js
// Prints today's daily newsletter as HTML on stdout, without sending anything.
// Used by the merged 15:10 email, which stitches this together with the plazas
// alert and the trading report. Reads what the 15:00 run already stored, so it
// costs no scraping and no Groq call.
// Usage: node --env-file=.env src/scripts/render-today.js [YYYY-MM-DD]

import { getDayApps, getDailyNews } from '../db/database.js';
import { renderDailyEmail } from '../email/templates.js';

const runDate = process.argv[2] || new Date().toISOString().split('T')[0];
const apps = getDayApps(runDate);
const news = getDailyNews(runDate) || [];

const { subject, html } = renderDailyEmail({
  date: runDate,
  apps_tested: apps,
  apps_skipped_dedup: 0,
  news_summary: news,
});

process.stdout.write(`<!--SUBJECT:${subject}-->\n${html}`);
