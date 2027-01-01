// 道具に共通の部品:入力の文字を数にする、金額の書き方をそろえる
(function (g) {
  "use strict";
  var MAX = 9999999;
  // 空は null、読み取れないものは NaN。全角の数字・カンマ・「円」は読み取る
  function parse(text) {
    var s = String(text).normalize("NFKC").replace(/[\s,円¥\\]/g, "");
    if (s === "") return String(text).trim() === "" ? null : NaN;
    return /^\d+$/.test(s) && Number(s) <= MAX ? Number(s) : NaN;
  }
  // 目安が入っていれば「約」、低いほうと高いほうが違えば「〜」
  function yen(lo, hi, about) {
    var f = function (n) { return n.toLocaleString("ja-JP"); };
    return (about ? "約" : "") + f(lo) + (hi !== lo ? "〜" + f(hi) : "") + "円";
  }
  // つまみで動かせる幅:目安の低いほうの半分から、高いほうの1.5倍まで。fine は、小さい金額の物もある持ち物の一覧で使う細かい刻み
  function span(lo, hi, fine) {
    var w = hi * 1.5 - lo * 0.5, step = w > 30000 ? 1000 : !fine || w > 10000 ? 500 : w > 1500 ? 100 : 50;
    return { min: Math.floor(lo * 0.5 / step) * step, max: Math.ceil(hi * 1.5 / step) * step, step: step };
  }
  // つまみの部品。box は .slide。動かすと onmove(金額) を呼ぶ
  function slider(box, range, onmove) {
    var knob = box.querySelector("input");
    ["min", "max", "step"].forEach(function (a) { knob[a] = range[a]; });
    box.querySelector("[data-min]").textContent = yen(range.min, range.min);
    box.querySelector("[data-max]").textContent = yen(range.max, range.max);
    knob.addEventListener("input", function () { onmove(Number(knob.value)); });
    box.classList.add("no-guide");
    function place(n) { return Math.min(1, Math.max(0, (n - range.min) / (range.max - range.min))); }      // 線の上の場所(0〜1)
    return {
      mark: function (lo, hi) {       // 目安の所に色を付ける。1つの金額のときは、つまみにかくれない長さの線にする
        box.style.setProperty("--a", place(lo));
        box.style.setProperty("--b", place(hi));
        box.classList.remove("no-guide");
        box.classList.toggle("one", lo === hi);
      },
      show: function (text) {       // 数字の欄に合わせて、つまみを動かす。幅の外の金額は、端で止まる
        var n = parse(text), ok = n !== null && !isNaN(n);
        if (ok || n === null) knob.value = n || 0;
        knob.setAttribute("aria-valuetext", ok ? yen(n, n) : n === null ? "まだ入れていません" : "数字の欄を読み取れません");
        box.classList.toggle("empty", !ok);       // 金額が入っていないときは、つまみの色をうすくする
      }
    };
  }
  var api = { parse: parse, yen: yen, span: span, slider: slider, NG: "金額を読み取れません。45000 のように、7けたまでの数字だけで入れてください。" };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else g.ToolNum = api;
})(this);
