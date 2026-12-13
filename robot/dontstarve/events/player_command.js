const fs = require('fs');
const path = require('path');

const commandHandlers = {};
const commandHandlersDir = path.join(__dirname, '../commands');

for (const file of fs.existsSync(commandHandlersDir) ? fs.readdirSync(commandHandlersDir) : []) {
    if (file.endsWith('.js')) {
        const key = path.basename(file, '.js');
        commandHandlers[key] = require(path.join(commandHandlersDir, file));
    }
}

module.exports = async (req, res) => {
    const body = req.body;
    const handler = commandHandlers[body.command];
    if (handler) await handler(body, res);
    return res.status(200).json({ ok: true });
};
