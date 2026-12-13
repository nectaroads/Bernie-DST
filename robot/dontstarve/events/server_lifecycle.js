const { getClientChannel, buildEmbed } = require('../../discord');
const { dotenv, messagebuffer } = require('../../variables');

const crashRole = '1252073341838299196';

module.exports = async (req, res) => {
  const { event, shard, sources, restartAt } = req.body;
  const channel = await getClientChannel(dotenv.GUILDID, dotenv.CHATROOM);
  if (!channel) return res.sendStatus(503);
  if (event === 'crash' && ['Master', 'Caves'].includes(shard)) {
    await channel.send({
      content: `<@&${crashRole}>`,
      embeds: [buildEmbed({
        color: 0xfd528c,
        description: `-# \`🚨\` · **Falha no servidor.** ${shard === 'Master' ? 'A superfície caiu.' : 'As cavernas caíram.'} O serviço vai tentar reiniciar.`
      })],
      allowedMentions: { roles: [crashRole] }
    });
    return res.sendStatus(204);
  }
  if (event === 'maintenance' && Array.isArray(sources) && Number.isSafeInteger(restartAt)) {
    const names = { game: "Don't Starve Together", mod: 'Bernie' };
    const updates = Object.keys(names).filter(key => sources.includes(key)).map(key => names[key]);
    if (!updates.length) return res.sendStatus(400);
    const message = `Atualização disponível para ${updates.join(' e ')}. O servidor reinicia em 10 minutos.`;
    await channel.send({
      embeds: [buildEmbed({
        color: 0xffb256,
        description: `-# \`⚠️\` · ${message}\nReinício previsto para <t:${restartAt}:t>.`
      })],
      allowedMentions: { parse: [] }
    });
    messagebuffer.buffer.push({ key: 'maintenance', message, expiresAt: restartAt });
    return res.sendStatus(204);
  }
  return res.sendStatus(400);
};
