// Pure scoreboard math (no DOM). Also loadable from node for checks.
// sb = contests[id] from data/contests.json: N = team handles, R = [[team, prob, minute, ac], ...].
// ICPC rules: solves desc, penalty asc; penalty per solve = AC minute + 20 * wrong tries before AC.

// Standings at elapsed minute t (runs with minute <= t).
// rows: [{name, k, pen, rank, cells}], cells[q] = {ac: minute | null, wrong, last}.
// cnt[q] = teams solved q, first[q] = earliest AC minute of q.
function standings(sb, t, extra) {
  const L = sb.L.length;
  const cnt = new Array(L).fill(0), first = new Array(L).fill(Infinity);
  const teams = new Map();
  const get = name => { let x = teams.get(name); if (!x) teams.set(name, x = { name, k: 0, pen: 0, cells: {}, mine: false }); return x; };
  const add = (name, q, m, ok) => {
    const r = get(name), c = r.cells[q] || (r.cells[q] = { ac: null, wrong: 0, last: 0 });
    if (c.ac !== null) return;
    c.last = m;
    if (ok) {
      c.ac = m; r.k++; r.pen += m + 20 * c.wrong; cnt[q]++;
      if (m < first[q]) first[q] = m;
    } else c.wrong++;
  };
  for (const [ti, q, m, ok] of sb.R) if (m <= t) add(sb.N[ti], q, m, ok);
  // extra = our own teams: {name: [[q, minute, ok], ...]} merged into the same board.
  if (extra) for (const name in extra) {
    get(name).mine = true;
    for (const [q, m, ok] of extra[name]) if (m <= t) add(name, q, m, ok);
  }
  const rows = [...teams.values()];
  rows.sort((a, b) => b.k - a.k || a.pen - b.pen || b.mine - a.mine);
  rows.forEach((r, i) => { r.rank = i && rows[i - 1].k === r.k && rows[i - 1].pen === r.pen ? rows[i - 1].rank : i + 1; });
  return { cnt, first, rows };
}

if (typeof module !== "undefined") module.exports = { standings };
