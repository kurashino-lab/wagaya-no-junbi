// 習い事の総額シミュレーター。計算はこの端末の中だけ。保存も送信もしない
(function () {
  "use strict";
  var node = typeof module !== "undefined" && module.exports;
  var N = node ? require("./tool.js") : window.ToolNum;
  var FIELDS = ["fee", "monthly", "yearly", "first"];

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
  var box = $("ls-cards"), tpl = $("ls-card"), kinds = Array.prototype.slice.call($("ls-kinds").querySelectorAll("input"));
  function el(card, f) { return card.querySelector('[data-f="' + f + '"]'); }
  // 習い事1つに、金額のカードを1枚。外してもカードは残し、選び直したときに入れた金額がもどるようにする
  var cards = kinds.map(function (k) {
    box.appendChild(tpl.content.cloneNode(true));
    var card = box.lastElementChild;
    card.querySelector("legend").textContent = k.value;
    card.querySelector("[data-hint]").textContent = k.dataset.lo === undefined ? "目安はありません。月謝を入れてください。"
      : "月謝の目安 " + N.yen(Number(k.dataset.lo), Number(k.dataset.hi), true) + (k.dataset.single === undefined ? "" : "(1つの記事だけ)");
    return card;
  });
  function refresh() {
    var years = Number($("ls-years").querySelector("input:checked").value), data = [], from = [], people = 0;
    kinds.forEach(function (k, i) {
      cards[i].hidden = !k.checked;
      if (!k.checked) return;
      var c = { kind: k.value, lo: k.dataset.lo === undefined ? null : Number(k.dataset.lo), hi: k.dataset.hi === undefined ? null : Number(k.dataset.hi) };
      FIELDS.forEach(function (f) { c[f] = el(cards[i], f).value; });
      for (var n = Number(el(cards[i], "people").value); n > 0; n--) { data.push(c); from.push(i); }
    });
    var r = sum(data, years), bad = {}, noFee = {};
    r.bad.forEach(function (b) { bad[from[b[0]] + "-" + b[1]] = true; });
    data.forEach(function (c, n) { if (c.lo === null && N.parse(c.fee) === null) noFee[from[n]] = true; });
    kinds.forEach(function (k, i) {                    // 入れた月謝を、上のボタンにも出す
      var note = k.closest("label").querySelector("small"), v = N.parse(el(cards[i], "fee").value);
      if (note.dataset.usual === undefined) note.dataset.usual = note.textContent;
      note.textContent = v === null || isNaN(v) ? note.dataset.usual : "月 " + N.yen(v, v, false);
    });
    cards.forEach(function (card, i) {
      FIELDS.forEach(function (f) {
        var ng = !!bad[i + "-" + f];
        el(card, f).setAttribute("aria-invalid", ng ? "true" : "false");
        card.querySelector('[data-err="' + f + '"]').textContent = ng ? N.NG : "";
      });
    });
    var show = function (p) { return r.count ? N.yen(p[0], p[1], r.about) : "—"; };
    $("ls-month").textContent = show(r.month);
    $("ls-year").textContent = show(r.year);
    $("ls-long").textContent = show(r.long);
    $("ls-n").textContent = years;
    $("ls-long-row").hidden = years === 1;           // 1年なら「最初の1年」と同じになるので、出さない
    $("ls-year").parentNode.classList.toggle("main-sum", years === 1);
    $("ls-more").hidden = !r.count;
    var nb = Object.keys(bad).length;
    $("ls-error").textContent = nb ? "読み取れない金額が" + nb + "つあります(0円で計算しています)"
      : Object.keys(noFee).length ? "ほかの習い事の月謝が、まだ入っていません(0円で計算しています)" : "";
    $("ls-ask").textContent = r.count ? "" : "1で、習い事をえらんでください。";
  }
  root.addEventListener("input", refresh);
  root.addEventListener("change", function (e) {
    if (e.target.value === "ほかの習い事" && e.target.checked) $("ls-more").open = true;
    refresh();
  });
  $("ls-print").addEventListener("click", function () { window.print(); });
  refresh();
})();
