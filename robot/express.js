const express = require('express');
const bodyParser = require('body-parser');
const path = require('path');
const fs = require('fs');
const { formatValue, print } = require('./tools');

const app = express();
app.use(bodyParser.json());
app.use(bodyParser.urlencoded({ extended: true }));

const dontstarveHandlers = Object.create(null);
const dontstarveHandlersDir = path.join(__dirname, './dontstarve/events');

fs.readdirSync(dontstarveHandlersDir).forEach(file => {
  if (file.endsWith('.js')) {
    const key = path.basename(file, '.js');
    dontstarveHandlers[key] = require(path.join(dontstarveHandlersDir, file));
  }
});

app.post('/bernie', (req, res) => {
  if (!req.body || typeof req.body.key !== "string") return res.status(200).json({ ok: true });
  res.setTimeout(8000, () => res.destroy());
  const bodyStr = Object.entries(req.body)
    .map(([k, v]) => `${k}: ${formatValue(v)}`)
    .join(', ');
  if (!['update', 'server_tps', 'server_population'].includes(req.body.key)) {
    print(`[Request] Express: Web request`);
    print(`[Log] Body: ${req.body.key}: ${bodyStr}`);
  }
  if (dontstarveHandlers[req.body.key]) return dontstarveHandlers[req.body.key](req, res);
  return res.status(200).json({ ok: true });
});

async function startExpress(PORT) {
  return new Promise((resolve, reject) => {
    app.listen(PORT, '127.0.0.1', error => {
      if (error) return reject(new Error(error));
      print(`[Setup] Express: Listening to: ${PORT}`);
      resolve();
    });
  }).catch(error => {
    print(`[Error] Express: Failed to start:${error}`);
  });
}

module.exports = { startExpress };
