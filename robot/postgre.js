require('dotenv').config();
const { Pool } = require('pg');
const { dotenv } = require('./variables');

const pool = new Pool({
  user: dotenv.DATABASEUSER,
  host: dotenv.DATABASEHOST,
  database: dotenv.DATABASENAME,
  password: dotenv.DATABASEPASSWORD,
  port: Number(dotenv.DATABASEPORT),
  connectionTimeoutMillis: 3000,
  statement_timeout: 4000,
  query_timeout: 5000
});

async function databaseQuery(order, params = null) {
  let res = await pool.query(order, params);
  return res;
}

module.exports = { databaseQuery };
