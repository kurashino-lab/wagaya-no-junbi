// 入学準備の費用シミュレーター。計算はこの端末の中だけ。保存も送信もしない
(function () {
  "use strict";
  var node = typeof module !== "undefined" && module.exports;
  var N = node ? require("./tool.js") : window.ToolNum, parse = N.parse;

  // rows: {name, on, text, guess}。guess は、金額が目安(低め・中くらい・高め)のままか
  function sum(rows) {
    var r = { total: 0, about: false, unknown: [], bad: [] };
    rows.forEach(function (x) {
      if (!x.on) return;
      var v = parse(x.text);
      if (v === null) { r.unknown.push(x.name); return; }
      if (isNaN(v)) { r.bad.push(x.name); return; }
      if (x.guess) r.about = true;
      r.total += v;
    });
    return r;
  }
  function yen(r) { return N.yen(r.total, r.total, r.about); }
  // 目安の何番目か(0=低め、1=中くらい、2=高め)から金額。1つしかない品目は、いつもその金額
  function pick(tiers, t) { return tiers[tiers.length === 3 ? t : 0]; }
  // まとめて変えたときの行。自分で入れた金額は残す
  function all(rows, t) {
    return rows.map(function (x) {
      return x.tiers.length && !x.own ? { name: x.name, on: x.on, text: String(pick(x.tiers, t)), guess: true } : x;
    });
  }
  // まとめてのボタンのどれに印を付けるか。自分で入れた物のほかが全部そろっているときだけ、その番号(ほかは null)
  function chosen(rows) {
    var used = rows.filter(function (x) { return x.on && x.tiers.length && !x.own; });
    var three = used.filter(function (x) { return x.tiers.length === 3; });
    if (!three.length || used.some(function (x) { return x.tier === null; })) return null;
    return three.every(function (x) { return x.tier === three[0].tier; }) ? three[0].tier : null;
  }
  if (node) { module.exports = { parse: parse, sum: sum, yen: yen, all: all, chosen: chosen }; return; }

  var root = document.querySelector("[data-cost]");
  if (!root) return;
  var list = function (el, q) { return Array.prototype.slice.call(el.querySelectorAll(q)); };
  var tabs = list(root, "#cost-all input");
  var rows = list(root, "[data-row]").map(function (row) {
    var box = document.getElementById(row.dataset.for), note = box.closest("label").querySelector("small");
    return { row: row, name: row.dataset.name, tiers: row.dataset.tiers ? row.dataset.tiers.split(",").map(Number) : [],
             box: box, note: note, usual: note.innerHTML, radios: list(row, 'input[type="radio"]'),
             input: row.querySelector('input[type="text"]'), err: row.querySelector(".tool-error"), tier: 1 };   // tier が null なら、自分で入れた金額
  });
  function set(x, t) {
    x.tier = t;
    x.input.value = x.tiers.length ? pick(x.tiers, t).toLocaleString("ja-JP") : "";
  }
  // 自分で入れて、読み取れる金額か。空や読み取れない文字は、まとめて変えると目安にもどす
  function own(x) { var v = parse(x.input.value); return x.tier === null && v !== null && !isNaN(v); }
  function refresh() {
    var data = rows.map(function (x) {
      return { name: x.name, on: x.box.checked, text: x.input.value, tiers: x.tiers, tier: x.tier,
               guess: x.tiers.length > 0 && x.tier !== null, own: own(x) };
    });
    var r = sum(data);
    rows.forEach(function (x, i) {
      var v = parse(x.input.value), ng = r.bad.indexOf(x.name) >= 0;
      x.row.hidden = !x.box.checked;
      x.radios.forEach(function (b, t) { b.checked = x.tier === t; });
      if (!x.box.checked || (v === null && !x.tiers.length)) x.note.innerHTML = x.usual;     // もとの目安。折らない指定ごと戻す
      else if (v === null || isNaN(v)) x.note.textContent = v === null ? "金額が未定" : "読み取れません";
      else x.note.textContent = N.yen(v, v, data[i].guess);     // えらんだ金額を、上のボタンにも出す
      x.input.setAttribute("aria-invalid", ng ? "true" : "false");
      x.err.textContent = ng ? N.NG : "";
    });
    var now = chosen(data);
    tabs.forEach(function (b, t) {
      b.checked = now === t;
      b.parentNode.querySelector("small").textContent = yen(sum(all(data, t)));
    });
    document.getElementById("cost-sum").textContent = yen(r);
    document.getElementById("cost-unknown").textContent =
      r.unknown.length ? "金額が未定:" + r.unknown.join("、") + "(合計に入っていません)" : "";
    document.getElementById("tool-error").textContent =
      r.bad.length ? "金額を読み取れません:" + r.bad.join("、") + "(合計に入っていません)" : "";
    // 上に残る合計の高さに合わせて、選んだ欄が下に隠れないようにする
    root.style.setProperty("--tool-top", root.querySelector(".tool-total").offsetHeight + 12 + "px");
  }
  rows.forEach(function (x) {
    x.box.addEventListener("change", refresh);
    x.input.addEventListener("input", function () { x.tier = null; refresh(); });
    x.radios.forEach(function (b, t) { b.addEventListener("change", function () { set(x, t); refresh(); }); });
  });
  tabs.forEach(function (b, t) {
    b.addEventListener("change", function () {
      rows.forEach(function (x) { if (x.tiers.length && !own(x)) set(x, t); });
      refresh();
    });
  });
  document.getElementById("cost-print").addEventListener("click", function () { window.print(); });
  document.getElementById("cost-reset").addEventListener("click", function () {
    rows.forEach(function (x) { x.box.checked = x.box.defaultChecked; set(x, 1); });
    refresh();
  });
  refresh();
  window.addEventListener("pageshow", refresh);      // 「戻る」で印だけが元に残っても、合計を合わせる
})();
