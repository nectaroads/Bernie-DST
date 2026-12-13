const { dontstarveserver } = require('../../variables');

module.exports = (_req, res) => {
  const { playersonline, populationObservedAt } = dontstarveserver;
  const fresh = Date.now() - populationObservedAt <= 25000;
  return res.json({ online: fresh ? playersonline : null });
};
