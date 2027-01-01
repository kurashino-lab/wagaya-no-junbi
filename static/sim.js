// 買う物の合計(入園準備・進級準備の下)。チェックした物の金額を足す。計算はこの端末の中だけ。保存も送信もしない
(function () {
  "use strict";
  var node = typeof module !== "undefined" && module.exports;
  var N = node ? require("./tool.js") : window.ToolNum;

  // items: 買う物の配列 {text, guess}。guess は、最初に入れてある目安のままか
  function sum(items) {
    var r = { total: 0, about: false, empty: 0, bad: [] };
    items.forEach(function (x, i) {
      var n = N.parse(x.text);
      if (n === null) r.empty++;
      else if (isNaN(n)) r.bad.push(i);
      else { r.total += n; r.about = r.about || x.guess; }
    });
    return r;
  }
  if (node) { module.exports = { sum: sum }; return; }

  var root = document.querySelector("[data-sim]");
  if (!root) return;
  var $ = function (id) { return document.getElementById(id); };
  var rows = Array.prototype.map.call(root.querySelectorAll(".sim-list > li"), function (li) {
    var row = { li: li, buy: li.querySelector("[data-buy]"), body: li.querySelector("[data-body]"), input: li.querySelector('input[type="text"]'), err: li.querySelector(".sim-err") };
    var box = li.querySelector("[data-slide]");
    if (box) {
      var lo = Number(li.dataset.lo), hi = Number(li.dataset.hi);
      row.slide = N.slider(box, N.span(lo, hi, true), function (n) {
        row.input.value = n.toLocaleString("ja-JP");
        row.input.dataset.guess = "";
      });
      row.slide.mark(lo, hi);
    }
    row.input.addEventListener("input", function () { row.input.dataset.guess = ""; });
    return row;
  });
  function refresh() {
    var on = rows.filter(function (r) { r.body.hidden = !r.buy.checked; return r.buy.checked; });
    var r = sum(on.map(function (x) { return { text: x.input.value, guess: x.input.dataset.guess === "1" }; }));
    on.forEach(function (x, i) {
      var ng = r.bad.indexOf(i) >= 0;
      x.input.setAttribute("aria-invalid", ng ? "true" : "false");
      x.err.textContent = ng ? N.NG : "";
      if (x.slide) x.slide.show(x.input.value);
    });
    $("sim-count").textContent = on.length;
    $("sim-sum").textContent = on.length ? N.yen(r.total, r.total, r.about) : "—";
    $("sim-msg").textContent = !on.length ? "買う物にチェックを入れると、合計が出ます。"
      : [r.bad.length ? "読み取れない金額が" + r.bad.length + "つあります。" : "", r.empty ? "金額が空の物が" + r.empty + "つあります。" : ""].join("") + (r.bad.length || r.empty ? "0円で計算しています。" : "");
  }
  // 下に貼り付く合計の箱に、金額の欄がかくれるときは、その分だけ画面を動かす
  function reveal(row) {
    var gap = row.body.getBoundingClientRect().bottom + 8 - root.querySelector(".sim-total").getBoundingClientRect().top;
    if (!row.body.hidden && gap > 0) window.scrollBy(0, gap);
  }
  root.addEventListener("input", refresh);
  root.addEventListener("change", refresh);
  rows.forEach(function (row) {
    row.buy.addEventListener("change", function () { refresh(); reveal(row); });
    row.input.addEventListener("focus", function () { reveal(row); });
  });
  window.addEventListener("pageshow", refresh);       // 「戻る」で帰ってきたときに、画面と合計をそろえる
  refresh();
})();
