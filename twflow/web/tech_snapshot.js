/* 瀏覽器版技術指標（與 twflow/tech.py 相同演算法），只用於產生儀表板快照 */
function techCompute(dates, closes, groupsOf, keys) {
  const fin = x => x != null && x === x && isFinite(x);
  const ma = (c, n, t) => { if (t - n + 1 < 0) return NaN; let s = 0; for (let i = t - n + 1; i <= t; i++) { if (!fin(c[i])) return NaN; s += c[i]; } return s / n; };
  const rsiF = (c, t, n = 14) => { if (t - n < 0) return NaN; let g = 0, l = 0; for (let i = t - n + 1; i <= t; i++) { if (!fin(c[i]) || !fin(c[i - 1])) return NaN; const d = c[i] - c[i - 1]; if (d > 0) g += d; else l -= d; } return g + l === 0 ? 50 : 100 * g / (g + l); };
  const T = dates.length, t = T - 1, b0 = Math.max(0, T - 20), nb = T - b0;
  const codes = [...new Set(dates.flatMap(d => Object.keys(closes[d] || {})))].sort();
  const ki = {}; keys.forEach((k, i) => ki[k] = i);
  const Z = () => keys.map(() => 0);
  const above = keys.map(() => Array(nb).fill(0)), cnt = keys.map(() => Array(nb).fill(0));
  const mA = Array(nb).fill(0), mC = Array(nb).fill(0);
  const bull = Z(), bear = Z(), nh = Z(), nl = Z(), rsis = keys.map(() => []);
  const rs = keys.map(() => Array(T).fill(0)), rn = keys.map(() => Array(T).fill(0));
  const stock = {}, mk = {bull: 0, bear: 0, nh: 0, nl: 0};
  for (const c of codes) {
    const s = dates.map(d => { const v = (closes[d] || {})[c]; return v == null ? NaN : v; });
    const gi = groupsOf(c).filter(k => k in ki).map(k => ki[k]);
    for (let j = 0; j < nb; j++) { const tt = b0 + j, m20 = ma(s, 20, tt); if (fin(m20) && fin(s[tt])) { const up = s[tt] > m20 ? 1 : 0; mC[j]++; mA[j] += up; gi.forEach(g => { cnt[g][j]++; above[g][j] += up; }); } }
    for (let tt = 1; tt < T; tt++) if (fin(s[tt]) && fin(s[tt - 1]) && s[tt - 1] > 0) { const r = s[tt] / s[tt - 1] - 1; gi.forEach(g => { rs[g][tt] += r; rn[g][tt]++; }); }
    if (!fin(s[t])) continue;
    const m5 = ma(s, 5, t), m20 = ma(s, 20, t), m60 = ma(s, 60, t), rsi = rsiF(s, t);
    const prev = s.slice(Math.max(0, t - 20), t).filter(fin);
    let f = '';
    if (fin(m60) && s[t] > m5 && m5 > m20 && m20 > m60) f += 'B'; else if (fin(m60) && s[t] < m5 && m5 < m20 && m20 < m60) f += 'b';
    if (prev.length >= 15 && s[t] > Math.max(...prev)) f += 'H'; else if (prev.length >= 15 && s[t] < Math.min(...prev)) f += 'L';
    if (f.includes('B')) mk.bull++; if (f.includes('b')) mk.bear++; if (f.includes('H')) mk.nh++; if (f.includes('L')) mk.nl++;
    gi.forEach(g => { if (f.includes('B')) bull[g]++; if (f.includes('b')) bear[g]++; if (f.includes('H')) nh[g]++; if (f.includes('L')) nl[g]++; if (fin(rsi)) rsis[g].push(rsi); });
    stock[c] = [fin(m20) ? Math.round((s[t] / m20 - 1) * 1000) / 10 : null, fin(rsi) ? Math.round(rsi) : null, f];
  }
  const rows = [], series = [];
  keys.forEach((k, g) => {
    const idx = [100]; for (let tt = 1; tt < T; tt++) idx.push(idx[tt - 1] * (1 + (rn[g][tt] ? rs[g][tt] / rn[g][tt] : 0)));
    const i20 = idx.map((_, tt) => ma(idx, 20, tt)), i5 = ma(idx, 5, t), vs = fin(i20[t]) ? idx[t] / i20[t] - 1 : NaN;
    const sgn = tt => fin(i20[tt]) ? idx[tt] > i20[tt] : null;
    const br = Array.from({length: nb}, (_, j) => cnt[g][j] ? Math.round(above[g][j] / cnt[g][j] * 100) : null);
    const bNow = br.length ? br[nb - 1] : null, sNow = sgn(t), sOld = t >= 3 ? sgn(t - 3) : null;
    let sig = 'N';
    if (sNow === true && sOld === false) sig = 'U'; else if (sNow === false && sOld === true) sig = 'D';
    else if (bNow != null && bNow >= 60 && fin(vs) && vs > 0 && fin(i5) && i5 > i20[t]) sig = 'S';
    else if (bNow != null && bNow <= 30 && fin(vs) && vs < 0) sig = 'W';
    const r = rsis[g].slice().sort((a, b) => a - b);
    rows.push([bNow, br.length >= 6 ? br[nb - 6] : null, bull[g], bear[g], nh[g], nl[g], r.length ? Math.round(r[Math.floor(r.length / 2)]) : null, fin(vs) ? Math.round(vs * 1000) / 10 : null, sig]);
    series.push(br);
  });
  return {g: rows, br: series, mbr: Array.from({length: nb}, (_, j) => mC[j] ? Math.round(mA[j] / mC[j] * 100) : null), mk, stock, days: T};
}
