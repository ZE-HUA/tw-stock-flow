/* 由逐日族群彙總資料 (RAW) 計算儀表板需要的指標。上市櫃合併後才計算占比。 */
function derive(RAW) {
  const W = [1, 5, 10], HEAT = 20, BASE = 20;
  const nD = RAW.dates.length, K = RAW.keys;
  const r2 = x => Math.round(x * 100) / 100, r1 = x => Math.round(x * 10) / 10;
  const gv = (di, ki, j) => { const a = RAW.g[di][ki]; return a ? a[j] : 0; };
  const sum = (a, b, f) => { let s = 0; for (let i = a; i < b; i++) s += f(i); return s; };
  const out = { asof: RAW.dates[nD - 1], keys: K, meta: RAW.meta || {}, top: RAW.top || [],
    dates: RAW.dates.slice(-HEAT), taiex: RAW.taiex.slice(-HEAT),
    mk: RAW.mk.slice(-HEAT).map(m => [r1(m[0]), m[2], m[3], r2(m[4]), r2(m[5]), r2(m[6])]),
    etf: RAW.etf.slice(-HEAT).map(e => r1(e[0])), tech: RAW.tech || null, inst_ok: RAW.inst_ok, win: {}, heat: [], heatRet: [] };
  for (const n of W) {
    const w0 = Math.max(0, nD - n), b0 = Math.max(0, w0 - BASE), nw = nD - w0, nb = w0 - b0;
    const mkW = sum(w0, nD, i => RAW.mk[i][0]), mkB = sum(b0, w0, i => RAW.mk[i][0]);
    let tx = 1; for (let i = w0; i < nD; i++) { const p = RAW.taiex[i] && RAW.taiex[i][1]; if (p != null && p === p) tx *= 1 + p / 100; }
    const mkt = { v: r1(mkW / nw), vr: nb ? r2((mkW / nw) / (mkB / nb)) : null, ret: r2((tx - 1) * 100),
      f: r2(sum(w0, nD, i => RAW.mk[i][4])), t: r2(sum(w0, nD, i => RAW.mk[i][5])), d: r2(sum(w0, nD, i => RAW.mk[i][6])),
      ef: r2(sum(w0, nD, i => RAW.etf[i][1])), et: r2(sum(w0, nD, i => RAW.etf[i][2])), ed: r2(sum(w0, nD, i => RAW.etf[i][3])),
      ev: r1(sum(w0, nD, i => RAW.etf[i][0]) / nw), n: nw, nb };
    const g = K.map((k, ki) => {
      const vW = sum(w0, nD, i => gv(i, ki, 0)), vB = sum(b0, w0, i => gv(i, ki, 0));
      const sW = mkW ? vW / mkW * 100 : 0, sB = mkB ? vB / mkB * 100 : null;
      let ret = 1; for (let i = w0; i < nD; i++) { const c = gv(i, ki, 1); if (c) ret *= 1 + gv(i, ki, 2) / c / 100; }
      return [r2(sW), sB == null ? null : r2(sW - sB), (nb && vB) ? r2((vW / nw) / (vB / nb)) : null, r2((ret - 1) * 100),
        r2(sum(w0, nD, i => gv(i, ki, 5))), r2(sum(w0, nD, i => gv(i, ki, 6))), r2(sum(w0, nD, i => gv(i, ki, 7))),
        gv(nD - 1, ki, 3), gv(nD - 1, ki, 4), r1(vW / nw), gv(nD - 1, ki, 1)];
    });
    out.win[n] = { mkt, g };
  }
  const h0 = Math.max(0, nD - HEAT);
  out.heat = K.map((k, ki) => RAW.dates.slice(h0).map((_, j) => { const i = h0 + j, m = RAW.mk[i][0]; return m ? r2(gv(i, ki, 0) / m * 100) : 0; }));
  out.heatRet = K.map((k, ki) => RAW.dates.slice(h0).map((_, j) => { const i = h0 + j, c = gv(i, ki, 1); return c ? r2(gv(i, ki, 2) / c) : null; }));
  out.chips = RAW.chips || null;
  out.margin = RAW.margin || null;
  out.sample = !!RAW.sample;
  out.flow = deriveFlow(RAW);
  return out;
}
/* 法人資金象限：每個族群每天的 x＝近 5 日三大法人累計買賣超、y＝近 5 日日均－近 20 日日均、s＝近 20 日成交值。
   另外算族群逐日法人淨額、連買連賣、跟平常比、買賣換邊、逆勢買超、市場情緒。 */
function deriveFlow(RAW) {
  // 最新交易日的法人資料還沒公布時，法人相關的計算以最後一個有法人資料的交易日為準
  const latest = RAW.dates[RAW.dates.length - 1];
  let cut = RAW.dates.length; if (RAW.iok) while (cut > 1 && RAW.iok[cut - 1] === false) cut--;
  if (cut < RAW.dates.length) RAW = Object.assign({}, RAW, {dates: RAW.dates.slice(0, cut), g: RAW.g.slice(0, cut), taiex: RAW.taiex.slice(0, cut), mk: RAW.mk.slice(0, cut)});
  const nD = RAW.dates.length, K = RAW.keys, REPLAY = 20, r2 = x => Math.round(x * 100) / 100;
  const net = (di, ki) => { const a = RAW.g[di][ki]; return a ? a[5] + a[6] + a[7] : 0; };
  const val = (di, ki) => { const a = RAW.g[di][ki]; return a ? a[0] : 0; };
  const ret = (di, ki) => { const a = RAW.g[di][ki]; return a && a[1] ? a[2] / a[1] : null; };
  const d0 = Math.max(0, nD - REPLAY), days = RAW.dates.slice(d0);
  const pos = (di, ki) => {
    const a5 = Math.max(0, di - 4), a20 = Math.max(0, di - 19); let x = 0, t20 = 0, s = 0;
    for (let i = a5; i <= di; i++) x += net(i, ki);
    for (let i = a20; i <= di; i++) { t20 += net(i, ki); s += val(i, ki); }
    return [r2(x), r2(x / (di - a5 + 1) - t20 / (di - a20 + 1)), Math.round(s)];
  };
  const q = days.map((_, j) => K.map((k, ki) => pos(d0 + j, ki)));
  const n20 = Math.min(20, nD - 1);
  const ins = K.map((k, ki) => {
    const ser = RAW.dates.map((_, di) => net(di, ki)), t = ser[nD - 1];
    const prior = ser.slice(Math.max(0, nD - 1 - n20), nD - 1), avgAbs = prior.length ? prior.reduce((a, b) => a + Math.abs(b), 0) / prior.length : 0;
    let st = 0; if (t) { const sg = Math.sign(t); for (let i = nD - 1; i >= 0 && Math.sign(ser[i]) === sg; i--) st += sg; }
    let stSum = 0; for (let i = nD - 1; i > nD - 1 - Math.abs(st); i--) stSum += ser[i];
    const prev4 = ser.slice(Math.max(0, nD - 5), nD - 1).reduce((a, b) => a + b, 0);
    // 逆勢買超：大盤跌超過 1%、族群平均也跌超過 0.5%，法人卻買超超過自己近 20 日平均的 1.5 倍（資料不足時門檻 3 億）
    const contra = [];
    for (let di = Math.max(1, nD - REPLAY); di < nD; di++) {
      const tx = RAW.taiex[di] && RAW.taiex[di][1], r = ret(di, ki), pr = ser.slice(Math.max(0, di - 20), di);
      const base = pr.length >= 5 ? Math.max(0.3, 1.5 * pr.reduce((a, b) => a + Math.abs(b), 0) / pr.length) : 3;
      if (tx != null && tx < -1 && r != null && r < -0.5 && ser[di] > base) contra.push([RAW.dates[di], r2(ser[di]), r2(r), r2(tx)]);
    }
    return { t: r2(t), st, stSum: r2(stSum), ratio: avgAbs ? r2(t / avgAbs) : null, avgAbs: r2(avgAbs), prev4: r2(prev4), contra,
      ser: ser.slice(-REPLAY).map(r2) };
  });
  // 市場情緒（本系統自訂，0～100，越高越恐慌）：漲跌家數、加權指數漲跌、外資買賣超相對平常、站上月線比例
  const mk = RAW.mk[nD - 1], tx = RAW.taiex[nD - 1] && RAW.taiex[nD - 1][1];
  const fser = RAW.mk.map(m => m[4]), fPrior = fser.slice(Math.max(0, nD - 1 - n20), nD - 1);
  const fAvg = fPrior.length ? fPrior.reduce((a, b) => a + Math.abs(b), 0) / fPrior.length : 0;
  const cl = x => Math.max(-1, Math.min(1, x));
  const parts = [[0.4, mk[2] + mk[3] ? (mk[3] - mk[2]) / (mk[2] + mk[3]) : 0], [0.3, tx == null ? null : -cl(tx / 2.5)], [0.2, fAvg ? -cl(mk[4] / fAvg / 2) : null]];
  const br = RAW.tech && RAW.tech.mbr ? RAW.tech.mbr[RAW.tech.mbr.length - 1] : null;
  if (br != null) parts.push([0.1, cl((50 - br) / 40)]);
  const wsum = parts.filter(p => p[1] != null).reduce((a, p) => a + p[0], 0);
  const mood = wsum ? Math.round(parts.filter(p => p[1] != null).reduce((a, p) => a + p[0] * (p[1] + 1) / 2, 0) / wsum * 100) : null;
  return { dates: days, hist: nD, instAsof: RAW.dates[nD - 1], latest, q, ins, mood, fser: fser.slice(-10).map(r2), fdates: RAW.dates.slice(-10), up: mk[2], dn: mk[3], tx };
}
if (typeof module !== 'undefined') module.exports = { derive, deriveFlow };
