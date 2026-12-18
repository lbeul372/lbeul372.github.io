// Pure scoreboard math (no DOM). Also loadable from node for checks.
// sb = contests[id] from data/contests.json. Ranking: solves desc, penalty asc.
function standings(sb, t) {
  const cnt = sb.L.map(() => 0);
  const rows = [];
  for (const [name, sol] of sb.T) {
    let k = 0, pen = 0;
    for (const [q, ac, shown] of sol) if (ac <= t) { k++; pen += shown; cnt[q]++; }
    if (k > 0) rows.push([name, k, pen]);
  }
  rows.sort((a, b) => b[1] - a[1] || a[2] - b[2]);
  return { cnt, rows };
}

// k = my solves, pen = my penalty (NaN if unknown). Returns [best, worst] rank.
function myRank(rows, k, pen) {
  const usePen = !isNaN(pen);
  const better = rows.filter(r => r[1] > k || (r[1] === k && usePen && r[2] < pen)).length;
  if (usePen || k === 0) return [better + 1, better + 1];
  const same = rows.filter(r => r[1] === k).length;
  return [better + 1, better + same + 1];
}

if (typeof module !== "undefined") module.exports = { standings, myRank };
