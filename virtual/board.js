// Pure scoreboard math (no DOM). Also loadable from node for checks.
// sb = contests[id] from data/contests.json. Ranking: solves desc, penalty asc.
// Each solve in data is [problemIdx, acMinute, shownMinute], shown = ac + 20*(tries-1).
const triesOf = (ac, shown) => Math.round((shown - ac) / 20) + 1;

// Standings at elapsed minute t.
// rows: [{name, k, pen, cells}] where cells[q] = {ac, tries} for solved problems.
// cnt[q] = teams solved q, first[q] = earliest AC minute of q (for first-solve marks).
function standings(sb, t) {
  const cnt = sb.L.map(() => 0), first = sb.L.map(() => Infinity);
  const rows = [];
  for (const [name, sol] of sb.T) {
    let k = 0, pen = 0;
    const cells = {};
    for (const [q, ac, shown] of sol) {
      if (ac > t) continue;
      k++; pen += shown; cnt[q]++;
      if (ac < first[q]) first[q] = ac;
      cells[q] = { ac, tries: triesOf(ac, shown) };
    }
    if (k > 0) rows.push({ name, k, pen, cells });
  }
  rows.sort((a, b) => b.k - a.k || a.pen - b.pen);
  // Shared rank for exact ties.
  rows.forEach((r, i) => { r.rank = i && rows[i - 1].k === r.k && rows[i - 1].pen === r.pen ? rows[i - 1].rank : i + 1; });
  return { cnt, first, rows };
}

// k = my solves, pen = my penalty (NaN if unknown). Returns [best, worst] rank.
function myRank(rows, k, pen) {
  const usePen = !isNaN(pen);
  const better = rows.filter(r => r.k > k || (r.k === k && usePen && r.pen < pen)).length;
  if (usePen || k === 0) return [better + 1, better + 1];
  const same = rows.filter(r => r.k === k).length;
  return [better + 1, better + same + 1];
}

if (typeof module !== "undefined") module.exports = { standings, myRank, triesOf };
