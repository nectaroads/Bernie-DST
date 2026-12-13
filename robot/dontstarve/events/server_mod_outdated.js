const { writeFile } = require('node:fs/promises');
const { dotenv } = require('../../variables');

module.exports = async (_req, res) => {
  if (!dotenv.STATE_DIRECTORY) return res.sendStatus(503);
  await writeFile(`${dotenv.STATE_DIRECTORY}/workshop-outdated`, String(Date.now()));
  return res.sendStatus(204);
};
