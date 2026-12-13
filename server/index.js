import express from 'express';
import path from 'path';
import { fileURLToPath } from 'url';
import fs from 'fs';
import { metrics, demoCases, guardrails } from './data.js';

const app = express();
const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
app.use(express.json());
app.get('/api/metrics', (_req, res) => res.json(metrics));
app.get('/api/cases', (req, res) => {
  const q = (req.query.q || '').toLowerCase();
  const status = req.query.status || '';
  res.json(demoCases.filter(c =>
    (!status || c.status === status) &&
    (!q || JSON.stringify(c).toLowerCase().includes(q))));
});
app.get('/api/guardrails', (_req, res) => res.json(guardrails));
app.post('/api/run', (_req, res) => res.json({
  demo: true,
  message: 'Demo run summary — dataset not included in this repo, so the Python agent was not executed. Headline metrics below are the real recorded results.',
  ...metrics,
}));
const dist = path.join(root, 'dist');
if (fs.existsSync(dist)) {
  app.use(express.static(dist));
  app.get('*', (_req, res) => res.sendFile(path.join(dist, 'index.html')));
}
const port = process.env.PORT || 5000;
app.listen(port, '127.0.0.1', () => console.log(`Orchestrate RSI Agent → http://127.0.0.1:${port}`));
