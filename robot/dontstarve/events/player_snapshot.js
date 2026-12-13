const { getClientChannel, buildEmbed } = require('../../discord');
const { dotenv } = require('../../variables');

module.exports = async (req, res) => {
  const { victim, userid, snapshot, expected, caves } = req.body;
  if (!/^[a-f0-9]{8}$/.test(snapshot) || !/^[a-f0-9]{8}$/.test(expected)) return res.sendStatus(400);
  const channel = await getClientChannel(dotenv.GUILDID, dotenv.MODROOM);
  if (channel) {
    await channel.send({
      embeds: [buildEmbed({
        color: 0xffb256,
        title: 'Checksum do Bernie divergente',
        description: `**${String(victim).slice(0, 80)}** · \`${userid}\` · ${caves ? 'Cavernas' : 'Superfície'}\nCliente \`${snapshot}\` · servidor \`${expected}\``
      })],
      allowedMentions: { parse: [] }
    });
  }
  return res.json({ ok: true });
};
