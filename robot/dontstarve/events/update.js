const { databaseGetUsers, databaseGetUserByUserId, databaseCreateUser, databaseSetUserById } = require('../../database/users');
const { dotenv, messagebuffer } = require('../../variables');

function publicLink(value) {
  try {
    const url = new URL(value);
    return url.protocol === 'https:' && !url.username && !url.password ? url.href : undefined;
  } catch {
    return undefined;
  }
}

let rankingInFlight = false;

async function refreshRanking(incomingUsers) {
  try {
    for (const player of incomingUsers) {
      const user = await databaseGetUserByUserId(player.userid);
      if (!user) await databaseCreateUser(player.name, player.userid);
      else if (user.name !== player.name) await databaseSetUserById(player.userid, { name: player.name });
    }

    if (incomingUsers.length > 0) {
      const users = await databaseGetUsers();
      const points = [...users].sort((a, b) => b.points - a.points);
      const oinks = [...users].sort((a, b) => b.oinks - a.oinks);
      for (const player of incomingUsers) {
        const user = users.find(u => u.userid === player.userid);
        if (!user) continue;
        messagebuffer.buffer.push({
          key: 'rank',
          userid: user.userid,
          pointsleaderboard: points.slice(0, 20),
          oinksleaderboard: oinks.slice(0, 20),
          player: {
            name: user.name, userid: user.userid, points: user.points, oinks: user.oinks,
            pointrank: points.findIndex(u => u.userid === player.userid) + 1,
            oinkrank: oinks.findIndex(u => u.userid === player.userid) + 1
          }
        });
      }
    }
  } catch (error) {
    console.error('[Bernie] Não foi possível atualizar o ranking:', error.message);
  } finally {
    rankingInFlight = false;
  }
}

module.exports = async (req, res) => {
  const now = Date.now();
  if (now - messagebuffer.lastcall > 3000) {
    const notices = messagebuffer.buffer.filter(item => item.key === 'maintenance' && item.expiresAt * 1000 > now);
    messagebuffer.buffer.splice(0, messagebuffer.buffer.length, ...notices);
  }
  messagebuffer.lastcall = now;
  const data = messagebuffer.buffer.splice(0).reverse();

  if (req.body.users) {
    data.push({
      key: 'links',
      discord: publicLink(dotenv.BERNIE_DISCORD_URL),
      github: publicLink(dotenv.BERNIE_GITHUB_URL)
    });
    const users = Object.values(req.body.users);
    if (users.length > 0 && !rankingInFlight) {
      rankingInFlight = true;
      refreshRanking(users);
    }
  }
  return res.json(data);
};
