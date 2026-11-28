/* Mô phỏng quầy x·y = L² — bản JavaScript của thư mục sim/ (Python).
   Cùng mô hình, cùng tham số; chỉ khác bộ sinh số ngẫu nhiên, nên kết quả
   lệch Python trong khoảng sai số thống kê chứ không trùng từng chữ số.
   Đơn vị thời gian: ngày. σ tính theo 1/√ngày. Mọi tỷ lệ là trên 1 đồng vốn.
   Dùng được ở 3 nơi: Web Worker (trang web), Node (test), và trang chính. */
(function (root) {
  "use strict";
  var DT = 12 / 86400;            // 1 khối Ethereum = 12 giây
  var BASE = { q0: 0.2, gbar: 0.003 };
  var GMAX = 0.02;

  // mulberry32 + Box–Muller: nhanh, có seed, chạy lại cho cùng kết quả
  function rng(seed) {
    var a = seed >>> 0, spare = null;
    function u() {
      a = (a + 0x6d2b79f5) >>> 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    }
    function normal() {
      if (spare !== null) { var s = spare; spare = null; return s; }
      var x = u() || 1e-12, y = u();
      var r = Math.sqrt(-2 * Math.log(x));
      spare = r * Math.sin(2 * Math.PI * y);
      return r * Math.cos(2 * Math.PI * y);
    }
    return { u: u, normal: normal };
  }

  // Giá sàn lớn: GBM không trôi, sigma có thể đổi theo từng khối (cú sốc)
  // Trả về mảng phẳng [khối * nP + đường], độ dài (nB+1)*nP
  function gbm(sigmaAt, nB, nP, seed, extraAt) {
    var R = rng(seed), out = new Float64Array((nB + 1) * nP), sq = Math.sqrt(DT);
    for (var j = 0; j < nP; j++) out[j] = 1;
    var lp = new Float64Array(nP);
    for (var i = 0; i < nB; i++) {
      var s = sigmaAt(i), drift = -0.5 * s * s * DT + (extraAt ? extraAt(i) : 0), o = (i + 1) * nP;
      for (j = 0; j < nP; j++) { lp[j] += s * sq * R.normal() + drift; out[o + j] = Math.exp(lp[j]); }
    }
    return out;
  }

  function regimes(spec) { // [[sigma, ngày], ...] -> sigma từng khối
    var a = [];
    spec.forEach(function (r) { var n = Math.round(r[1] / DT); for (var k = 0; k < n; k++) a.push(r[0]); });
    return Float64Array.from(a);
  }

  // Giá 1 phút thật -> giá từng khối 12 s bằng cầu Brown kết thúc đúng giá phút sau
  function bridge(closes, sub, nP, seed, win) {
    win = win || 60;
    var R = rng(seed), nM = closes.length - 1;
    var r = new Float64Array(nM), pre = new Float64Array(nM + 1);
    for (var i = 0; i < nM; i++) { r[i] = Math.log(closes[i + 1] / closes[i]); pre[i + 1] = pre[i] + r[i] * r[i]; }
    // = np.convolve(r², ones(60)/60, "same"): cửa sổ [i-30, i+29]
    var v = new Float64Array(nM), h = (win - 1) >> 1;
    for (i = 0; i < nM; i++) {
      var lo = Math.max(0, i + h - win + 1), hi = Math.min(nM - 1, i + h);
      v[i] = Math.max((pre[hi + 1] - pre[lo]) / win, 1e-12);
    }
    var nB = nM * sub, out = new Float64Array((nB + 1) * nP), sig = new Float64Array(nB);
    var lp = new Float64Array(nP), z = new Float64Array(sub);
    for (var j = 0; j < nP; j++) { lp[j] = 0; out[j] = 1; }
    for (i = 0; i < nM; i++) {
      var sd = Math.sqrt(v[i] / sub), s = Math.sqrt(v[i] / DT);
      for (var k = 0; k < sub; k++) sig[i * sub + k] = s;
      for (j = 0; j < nP; j++) {
        var sum = 0;
        for (k = 0; k < sub; k++) { z[k] = R.normal() * sd; sum += z[k]; }
        var fix = (r[i] - sum) / sub;
        for (k = 0; k < sub; k++) { lp[j] += z[k] + fix; out[(i * sub + k + 1) * nP + j] = Math.exp(lp[j]); }
      }
    }
    return { prices: out, sigma: sig, nB: nB };
  }

  // Các kiểu phí. f(sHat, sTrue) -> phí γ (0,003 = 0,3%)
  function policy(spec) {
    var sq = Math.sqrt(DT / 2);
    switch (spec.type) {
      case "fixed": return function () { return spec.g; };
      case "tiered": return function (s) { return s > 0.05 ? 0.01 : s > 0.03 ? 0.003 : 0.0005; };
      case "volfee": return function (s) { return Math.min(spec.gmax || GMAX, Math.max(spec.gmin, spec.eta * s * sq)); };
      case "opt": return function (_, st) { return interp(st, spec.table); };
    }
    throw new Error("policy?");
  }

  function interp(x, t) { // như np.interp: kẹp ở hai đầu
    if (x <= t[0][0]) return t[0][1];
    for (var i = 1; i < t.length; i++) if (x <= t[i][0]) {
      var a = t[i - 1], b = t[i];
      return a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0]);
    }
    return t[t.length - 1][1];
  }

  // Vòng chợ: oracle -> phí -> dân lướt sóng -> khách thường. Như market.simulate.
  function simulate(prices, nB, nP, spec, sigmaAt, opt) {
    opt = opt || {};
    var q0 = opt.q0 || BASE.q0, gbar = opt.gbar || BASE.gbar, rec = opt.recordEvery || 300;
    var gas = opt.gas || 0, atk = opt.attack || 0;   // gas: chi phí 1 lần lướt / vốn quầy; atk: biên độ đẩy giá trước mỗi lần đo
    var f = policy(spec), cex = spec.type === "tiered";
    var every = 25, tau = every * DT, lam = Math.pow(0.5, tau / (opt.halfLife || 1 / 24));
    var atkCost = 0, feeAtk = new Float64Array(nP), gPrev = new Float64Array(nP), tsP = [];
    var vr = new Float64Array(nP).fill(sigmaAt(0) * sigmaAt(0));
    var last = new Float64Array(nP), p = new Float64Array(nP);
    var arb = new Float64Array(nP), feeA = new Float64Array(nP), feeN = new Float64Array(nP);
    // oracle đọc giá quầy (giá đầu khối), riêng "bậc thang" đọc giá sàn lớn như Python
    for (var j = 0; j < nP; j++) { p[j] = prices[j]; last[j] = cex ? prices[nP + j] : prices[j]; }
    var tsT = [], tsEx = [], tsG = [];
    for (var i = 0; i < nB; i++) {
      var o = (i + 1) * nP, st = sigmaAt(i), sample = i % every === 0 && i > 0, gSum = 0;
      for (j = 0; j < nP; j++) {
        var S = prices[o + j];
        if (atk && sample) { // như e5.push: kẻ xấu đẩy giá quầy lên/xuống ngay trước lần đo
          var p0 = p[j], pa = p0 * Math.exp(((i / every) | 0) % 2 ? atk : -atk), V0 = Math.sqrt(p0) + S / Math.sqrt(p0);
          var fa = gPrev[j] * Math.abs(Math.sqrt(pa) - Math.sqrt(p0));
          atkCost += ((Math.sqrt(pa) - Math.sqrt(p0)) + S * (1 / Math.sqrt(pa) - 1 / Math.sqrt(p0)) + fa) / V0;
          feeAtk[j] += fa / V0; p[j] = pa;
        }
        var src = cex ? S : p[j];
        if (sample) { var lr = Math.log(src / last[j]); vr[j] = lam * vr[j] + (1 - lam) * lr * lr / tau; last[j] = src; }
        var g = f(Math.sqrt(vr[j]), st), eg = Math.exp(g), pj = p[j];
        gSum += g; gPrev[j] = g;
        var sp = Math.sqrt(pj), x0 = 1 / sp, y0 = sp, V = y0 + S * x0;
        if (S > pj * eg || S < pj / eg) {
          var up = S > pj * eg, pn = up ? S / eg : S * eg, sn = Math.sqrt(pn);
          var dx = x0 - 1 / sn, dy = sn - y0, pr = (up ? dx * S - dy * eg : -dy + dx * eg * S) / V;
          if (pr > gas) { // lời không đủ trả gas thì dân lướt sóng đứng ngoài
            arb[j] += pr;
            feeA[j] += (up ? dy * (eg - 1) : -dx * (eg - 1) * S) / V;
            p[j] = pn;
          }
        }
        feeN[j] += g * q0 * Math.exp(-g / gbar) * DT;
      }
      if ((i + 1) % rec === 0) {
        var ex = 0;
        for (j = 0; j < nP; j++) ex += feeN[j] + feeAtk[j] - arb[j];
        tsT.push((i + 1) * DT); tsEx.push(ex / nP); tsG.push(gSum / nP);
        if (opt.trackP) tsP.push(p[0]);
      }
    }
    var T = nB * DT;
    function stats(a) { // trung bình, nửa khoảng tin cậy 95%, theo tỷ lệ/ngày
      var m = 0, k; for (k = 0; k < nP; k++) m += a[k]; m /= nP;
      var s2 = 0; for (k = 0; k < nP; k++) s2 += (a[k] - m) * (a[k] - m);
      return { mean: m / T, ci: nP > 1 ? 1.96 * Math.sqrt(s2 / (nP - 1)) / Math.sqrt(nP) / T : 0 };
    }
    var exA = new Float64Array(nP);
    for (j = 0; j < nP; j++) exA[j] = feeN[j] + feeAtk[j] - arb[j];
    return { days: T, arb: stats(arb), feeArb: stats(feeA), feeNoise: stats(feeN), excess: stats(exA),
             feeAtk: stats(feeAtk), atkCost: atkCost / nP / T, tsT: tsT, tsExcess: tsEx, tsGamma: tsG, tsP: tsP };
  }

  // Kịch bản cài sẵn — đúng tham số của các file sim/experiments/*.py
  function policySet(table, etaStar) {
    return [
      ["Cố định 0,05%", { type: "fixed", g: 0.0005 }],
      ["Cố định 0,3%", { type: "fixed", g: 0.003 }],
      ["Cố định 1%", { type: "fixed", g: 0.01 }],
      ["Bậc thang", { type: "tiered" }],
      ["Phí giờ cao điểm", { type: "volfee", eta: etaStar, gmin: 0.003 }],
      ["Tối ưu (biết trước σ)", { type: "opt", table: table }],
    ];
  }

  function runE1(o) { // không phí: lời dân lướt sóng = σ²/8
    var out = [];
    [0.01, 0.02, 0.04, 0.06, 0.08, 0.1].forEach(function (s, k) {
      var nB = Math.round(1 / DT), pr = gbm(function () { return s; }, nB, o.paths, o.seed + k);
      var r = simulate(pr, nB, o.paths, { type: "fixed", g: 0 }, function () { return s; });
      out.push({ sigma: s, sim: r.arb.mean, ci: r.arb.ci, theory: s * s / 8 });
      if (o.progress) o.progress((k + 1) / 6);
    });
    return out;
  }

  function runE3(o) { // 2 ngày yên (3%), 1 ngày bão (10%), 2 ngày yên
    var sig = regimes([[0.03, 2], [0.1, 1], [0.03, 2]]), nB = sig.length;
    var sAt = function (i) { return sig[i]; };
    var pr = gbm(sAt, nB, o.paths, o.seed), set = policySet(o.table, o.etaStar), out = [];
    set.forEach(function (ps, k) {
      var r = simulate(pr, nB, o.paths, ps[1], sAt);
      var crash = r.tsGamma.slice(Math.floor(2 / (300 * DT)), Math.floor(3 / (300 * DT)));
      out.push({ policy: ps[0], excessBps: r.excess.mean * r.days * 1e4, ciBps: r.excess.ci * r.days * 1e4,
                 arbBps: r.arb.mean * r.days * 1e4, feeBps: r.feeNoise.mean * r.days * 1e4,
                 crashFeePct: crash.reduce(function (a, b) { return a + b; }, 0) / crash.length * 100 });
      if (o.progress) o.progress((k + 1) / set.length);
    });
    return out;
  }

  function runReal(o) { // giá ETH/USDT 1 phút thật, 5 khối mỗi phút
    var c = o.closes, c0 = c[0], norm = new Float64Array(c.length);
    for (var i = 0; i < c.length; i++) norm[i] = c[i] / c0;
    var b = bridge(norm, 5, o.paths, o.seed), sAt = function (k) { return b.sigma[k]; };
    var set = o.policies || policySet(o.table, o.etaStar), out = [];
    set.forEach(function (ps, k) {
      var r = simulate(b.prices, b.nB, o.paths, ps[1], sAt, { recordEvery: o.recordEvery || 300, trackP: o.trackP });
      out.push({ policy: ps[0], excessBps: r.excess.mean * r.days * 1e4, arbBps: r.arb.mean * r.days * 1e4,
                 feeBps: r.feeNoise.mean * r.days * 1e4, tsT: r.tsT, tsExcess: r.tsExcess, tsGamma: r.tsGamma, tsP: r.tsP });
      if (o.progress) o.progress((k + 1) / set.length);
    });
    return out;
  }

  // Phòng thử "Nếu": một kịch bản tuỳ ý, so phí cố định với phí giờ cao điểm trên cùng bộ đường giá
  function runWhatIf(o) {
    var nB = Math.round(o.days / DT), sAt = function () { return o.sigma; };
    var mu = Math.log(1 + (o.trend || 0)) / o.days * DT;               // cả kỳ tăng/giảm trend
    var k0 = Math.floor((o.shockAt == null ? 0.5 : o.shockAt) * nB), m = 300; // cú sốc kéo dài 1 giờ
    var sh = o.shock ? Math.log(1 + o.shock) / m : 0;
    var extra = function (i) { return mu + (sh && i >= k0 && i < k0 + m ? sh : 0); };
    var pr = gbm(sAt, nB, o.paths, o.seed, extra);
    var common = { q0: o.q0, gbar: o.gbar, gas: o.gas, halfLife: o.halfLife, recordEvery: Math.max(25, Math.round(nB / 240)), trackP: true };
    var vol = { type: "volfee", eta: o.eta || 8, gmin: o.floor || 0.003, gmax: o.cap || 0.02 }, out = [];
    var set = [["Cố định 0,05%", { type: "fixed", g: 0.0005 }], ["Cố định 0,3%", { type: "fixed", g: 0.003 }],
               ["Cố định 1%", { type: "fixed", g: 0.01 }], ["Phí giờ cao điểm", vol]];
    set.forEach(function (ps, k) {
      var opt = Object.assign({}, common, ps[1].type === "volfee" ? { attack: o.attack } : {});
      var r = simulate(pr, nB, o.paths, ps[1], sAt, opt);
      out.push({ policy: ps[0], days: r.days, excess: r.excess.mean * r.days, ci: r.excess.ci * r.days,
                 arb: r.arb.mean * r.days, fee: r.feeNoise.mean * r.days, feeAtk: r.feeAtk.mean * r.days, atkCost: r.atkCost * r.days,
                 tsT: r.tsT, tsExcess: r.tsExcess, tsGamma: r.tsGamma, tsP: r.tsP });
      if (o.progress) o.progress((k + 1) / set.length);
    });
    var price = [], st = Math.max(1, Math.floor(nB / 240));
    for (var i = 0; i <= nB; i += st) price.push(pr[i * o.paths]);
    return { policies: out, price: price };
  }

  function decodeMonth(m) { // giá theo cent, mã hoá chênh lệch
    var d = m.d.split(","), c = new Float64Array(d.length), acc = 0;
    for (var i = 0; i < d.length; i++) { acc += +d[i]; c[i] = acc / 100; }
    return c;
  }

  var api = { DT: DT, BASE: BASE, rng: rng, gbm: gbm, regimes: regimes, bridge: bridge, simulate: simulate,
              policy: policy, interp: interp, policySet: policySet, runE1: runE1, runE3: runE3, runReal: runReal, runWhatIf: runWhatIf,
              decodeMonth: decodeMonth };
  root.VF = api;
  if (typeof module !== "undefined") module.exports = api;

  // Chạy trong Web Worker: nhận {job, ...}, trả tiến độ và kết quả
  if (typeof WorkerGlobalScope !== "undefined" && root instanceof WorkerGlobalScope) {
    root.onmessage = function (e) {
      var o = e.data, t0 = Date.now();
      o.progress = function (x) { root.postMessage({ id: o.id, progress: x }); };
      try {
        var fn = { e1: runE1, e3: runE3, real: runReal, whatif: runWhatIf }[o.job];
        var res = fn(o);
        root.postMessage({ id: o.id, done: true, result: res, ms: Date.now() - t0 });
      } catch (err) { root.postMessage({ id: o.id, error: String(err && err.message || err) }); }
    };
  }
})(typeof self !== "undefined" ? self : this);
