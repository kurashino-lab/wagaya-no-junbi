// 習い事の総額シミュレーター。計算はこの端末の中だけ。保存も送信もしない
(function () {
  "use strict";
  var node = typeof module !== "undefined" && module.exports;
  var N = node ? require("./tool.js") : window.ToolNum;
  var FIELDS = ["fee", "monthly", "yearly", "first"], MAX_CARDS = 8;

  // cards: {kind, lo, hi, fee, monthly, yearly, first}。lo・hi は月謝の目安(ないときは null)。選んでいないものは数えない
  function sum(cards, years) {
    var r = { month: [0, 0], year: [0, 0], long: [0, 0], about: false, count: 0, bad: [], noFee: 0 };
    cards.forEach(function (c, i) {
      var v = {};
      FIELDS.forEach(function (f) {
        v[f] = N.parse(c[f]);
        if (v[f] !== null && isNaN(v[f])) { r.bad.push([i, f]); v[f] = f === "fee" ? NaN : 0; }
      });
      if (!c.kind) return;
      r.count++;
      var fee;
      if (v.fee === null) {
        fee = c.lo === null ? [0, 0] : [c.lo, c.hi];
        if (c.lo === null) r.noFee++; else r.about = true;
      } else {
        fee = isNaN(v.fee) ? [0, 0] : [v.fee, v.fee];       // 読み取れない月謝は、目安にもどさず0にして知らせる
      }
      [0, 1].forEach(function (k) {
        var m = fee[k] + (v.monthly || 0), y = m * 12 + (v.yearly || 0), first = v.first || 0;
        r.month[k] += m;
        r.year[k] += y + first;
        r.long[k] += y * years + first;
      });
    });
    return r;
  }
  if (node) { module.exports = { sum: sum }; return; }

  var root = document.querySelector("[data-lessons]");
  if (!root) return;
  var $ = function (id) { return document.getElementById(id); };
  var box = $("ls-cards"), tpl = $("ls-card");
  function cards() { return Array.prototype.slice.call(box.children); }
  function el(card, f) { return card.querySelector('[data-f="' + f + '"]'); }
  function refresh() {
    var list = cards(), years = Number($("ls-years").value);
    var data = list.map(function (card, i) {
      card.querySelector("legend").textContent = (i + 1) + "つ目";
      card.querySelector("[data-remove]").hidden = list.length === 1;
      var o = el(card, "kind").selectedOptions[0], c = { kind: o.value, lo: null, hi: null };
      if (o.dataset.lo) { c.lo = Number(o.dataset.lo); c.hi = Number(o.dataset.hi); }
      FIELDS.forEach(function (f) { c[f] = el(card, f).value; });
      card.querySelector("[data-hint]").textContent = !c.kind ? "" : c.lo === null ? "目安はありません。月謝を入れてください。"
        : "月謝の目安 " + N.yen(c.lo, c.hi, true) + (o.dataset.single === undefined ? "" : "(1つの記事だけ)");
      return c;
    });
    var r = sum(data, years), bad = r.bad.map(function (b) { return b.join("-"); });
    list.forEach(function (card, i) {
      FIELDS.forEach(function (f) {
        var ng = bad.indexOf(i + "-" + f) >= 0;
        el(card, f).setAttribute("aria-invalid", ng ? "true" : "false");
        card.querySelector('[data-err="' + f + '"]').textContent = ng ? N.NG : "";
      });
    });
    var show = function (p) { return r.count ? N.yen(p[0], p[1], r.about) : "—"; };
    $("ls-month").textContent = show(r.month);
    $("ls-year").textContent = show(r.year);
    $("ls-long").textContent = show(r.long);
    $("ls-n").textContent = years;
    $("ls-error").textContent = r.bad.length ? "読み取れない金額が" + r.bad.length + "つあります(0円で計算しています)"
      : r.noFee ? "月謝を入れていない習い事が" + r.noFee + "つあります(0円で計算しています)" : "";
    $("ls-ask").textContent = r.count ? "" : "下の欄で、習い事を選んでください。";
    $("ls-add").disabled = list.length >= MAX_CARDS;
    root.style.setProperty("--tool-top", root.querySelector(".tool-total").offsetHeight + 12 + "px");
  }
  function add(focus) {
    box.appendChild(tpl.content.cloneNode(true));
    refresh();
    if (focus) el(box.lastElementChild, "kind").focus();
  }
  box.addEventListener("input", refresh);
  box.addEventListener("change", refresh);
  box.addEventListener("click", function (e) {
    var b = e.target.closest("[data-remove]");
    if (!b) return;
    b.closest("fieldset").remove();
    refresh();
    $("ls-add").focus();
  });
  $("ls-years").addEventListener("change", refresh);
  $("ls-add").addEventListener("click", function () { add(true); });
  $("ls-print").addEventListener("click", function () { window.print(); });
  add(false);
})();
