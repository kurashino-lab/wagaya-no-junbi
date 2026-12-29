// 入学準備の費用シミュレーター。計算はこの端末の中だけ。保存も送信もしない
(function () {
  "use strict";
  var node = typeof module !== "undefined" && module.exports;
  var N = node ? require("./tool.js") : window.ToolNum, parse = N.parse;

  // rows: {name, on, lo, hi, text}。lo・hi は目安(ないときは null)
  function sum(rows) {
    var r = { lo: 0, hi: 0, about: false, count: 0, unknown: [], bad: [] };
    rows.forEach(function (x) {
      if (!x.on) return;
      var v = parse(x.text);
      if (v !== null && isNaN(v)) { r.bad.push(x.name); return; }
      if (v === null && x.lo === null) { r.unknown.push(x.name); return; }
      if (v === null) r.about = true;
      r.lo += v === null ? x.lo : v;
      r.hi += v === null ? x.hi : v;
      r.count++;
    });
    return r;
  }
  function yen(r) { return N.yen(r.lo, r.hi, r.about); }
  if (node) { module.exports = { parse: parse, sum: sum, yen: yen }; return; }

  var root = document.querySelector("[data-cost]");
  if (!root) return;
  var rows = Array.prototype.map.call(root.querySelectorAll("[data-row]"), function (row) {
    var num = function (k) { return row.dataset[k] === undefined ? null : Number(row.dataset[k]); };
    var box = document.getElementById(row.dataset.for), note = box.closest("label").querySelector("small");
    return { name: row.dataset.name, lo: num("lo"), hi: num("hi"), box: box, note: note, usual: note.innerHTML,
             input: row.querySelector('input[type="text"]'), err: row.querySelector(".tool-error"), auto: false };
  });
  function refresh() {
    var r = sum(rows.map(function (x) {
      return { name: x.name, on: x.box.checked, lo: x.lo, hi: x.hi, text: x.input.value };
    }));
    rows.forEach(function (x) {
      var v = parse(x.input.value);
      if (v === null || isNaN(v)) x.note.innerHTML = x.usual;     // もとの目安。折らない指定ごと戻す
      else x.note.textContent = N.yen(v, v, false);     // 入れた金額を、上のボタンにも出す
      var ng = r.bad.indexOf(x.name) >= 0;
      x.input.setAttribute("aria-invalid", ng ? "true" : "false");
      x.err.textContent = ng ? N.NG : "";
    });
    document.getElementById("cost-sum").textContent = yen(r);
    document.getElementById("cost-unknown").textContent =
      r.unknown.length ? "金額が未定:" + r.unknown.join("、") + "(合計に入っていません)" : "";
    document.getElementById("tool-error").textContent =
      r.bad.length ? "読み取れない金額が" + r.bad.length + "つあります(合計に入っていません)" : "";
    // 上に残る合計の高さに合わせて、選んだ欄が下に隠れないようにする
    root.style.setProperty("--tool-top", root.querySelector(".tool-total").offsetHeight + 12 + "px");
  }
  rows.forEach(function (x) {
    x.box.addEventListener("change", function () { x.auto = false; refresh(); });
    x.input.addEventListener("input", function () {
      var filled = x.input.value.trim() !== "";
      if (filled && !x.box.checked) { x.box.checked = true; x.auto = true; }        // 金額を入れたら、買う物として数える
      else if (!filled && x.auto) { x.box.checked = false; x.auto = false; }        // 消したら、付けた印も元に戻す
      refresh();
    });
  });
  document.getElementById("cost-print").addEventListener("click", function () { window.print(); });
  document.getElementById("cost-reset").addEventListener("click", function () {
    rows.forEach(function (x) { x.box.checked = x.box.defaultChecked; x.input.value = ""; x.auto = false; });
    refresh();
  });
  refresh();
  window.addEventListener("pageshow", refresh);      // 「戻る」で印だけが元に残っても、合計を合わせる
})();
