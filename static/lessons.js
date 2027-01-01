// 習い事の総額シミュレーター。子どもごとに、習い事・月謝・期間(学年)を入れる。計算はこの端末の中だけ。保存も送信もしない
(function () {
  "use strict";
  var node = typeof module !== "undefined" && module.exports;
  var N = node ? require("./tool.js") : window.ToolNum;
  var EXTRA = ["monthly", "yearly", "first"];

  // kids: 子どもごとの習い事の配列。習い事は {fees, monthly, yearly, first, from, to}
  // fees: 月謝の欄 {f, text, guess, from, to} の配列。ふつうは1つ。塾は学校の段階ごとに分かれ、from〜to の学年に使う
  // guess は、月謝が最初に入れてある目安のままか(書きかえたら false)。from・to は学年の番号で、to の学年の終わりまで習う
  function sum(kids) {
    var r = { total: 0, about: false, count: 0, bad: [], noFee: [], kids: [] };
    kids.forEach(function (cards, k) {
      var kid = { total: 0, peak: 0, peakFrom: null, peakTo: null, about: false, count: cards.length, items: [] }, months = {};
      cards.forEach(function (c, i) {
        var v = {};
        function num(f, text) {       // 読み取れない金額は、0円にして知らせる
          var n = N.parse(text);
          if (n !== null && isNaN(n)) { r.bad.push([k, i, f]); return 0; }
          return n;
        }
        EXTRA.forEach(function (f) { v[f] = num(f, c[f]) || 0; });
        var guess = false, empty = false, t = v.first;
        c.fees.forEach(function (fee) {
          var a = Math.max(c.from, fee.from), b = Math.min(c.to, fee.to);
          if (a > b) return;                   // 習う期間に入らない段階の欄は、使わない
          var n = num(fee.f, fee.text), m = (n || 0) + v.monthly;
          if (n === null) empty = true;
          if (fee.guess && n > 0) guess = true;
          for (var g = a; g <= b; g++) { months[g] = (months[g] || 0) + m; t += m * 12 + v.yearly; }
        });
        if (empty) r.noFee.push([k, i]);
        kid.about = kid.about || guess;
        kid.items.push({ total: t, about: guess });
        kid.total += t;
      });
      // 1か月の金額がいちばん大きい学年。同じ金額が続くときは、続いている所までをまとめる
      Object.keys(months).map(Number).sort(function (a, b) { return a - b; }).forEach(function (g) {
        if (kid.peakFrom === null || months[g] > kid.peak) { kid.peak = months[g]; kid.peakFrom = kid.peakTo = g; }
        else if (months[g] === kid.peak && kid.peakTo === g - 1) kid.peakTo = g;
      });
      r.kids.push(kid);
      r.total += kid.total;
      r.count += kid.count;
      r.about = r.about || kid.about;
    });
    return r;
  }
  // 塾の目安:えらんだ学年の1年分(千円)をならして、1か月の金額にする。百円の位に丸める
  function usual(years, first, last) {
    var used = years.slice(first, last + 1), all = used.reduce(function (a, b) { return a + b; }, 0);
    return Math.round(all * 10 / 12 / used.length) * 100;
  }
  if (node) { module.exports = { sum: sum, usual: usual }; return; }

  var root = document.querySelector("[data-lessons]");
  if (!root) return;
  var $ = function (id) { return document.getElementById(id); };
  var list = function (el, q) { return Array.prototype.slice.call(el.querySelectorAll(q)); };
  function el(card, f) { return card.querySelector('[data-f="' + f + '"]'); }
  var tabs = list($("ls-tabs"), "label"), outs = list($("ls-sums"), "p");
  // 目安のない「ほかの習い事」のつまみは、0円から、ほかの習い事でいちばん高い所まで
  var top = Math.max.apply(null, list($("ls-kid").content, "[data-hi]").map(function (t) { return N.span(Number(t.dataset.lo), Number(t.dataset.hi)).max; }));
  // 人数を減らしたり習い事を外したりしても、欄は残す。もどしたときに、入れた金額もそのまま出る
  var kids = tabs.map(function (tab, k) {
    $("ls-kids").appendChild($("ls-kid").content.cloneNode(true));
    var panel = $("ls-kids").lastElementChild, name = k + 1 + "人目";
    panel.setAttribute("aria-label", name);
    panel.querySelector("[data-name]").textContent = name;
    return { panel: panel, rows: list(panel, ".tiles input").map(function (tile, i) {
      panel.querySelector("[data-cards]").appendChild($("ls-card").content.cloneNode(true));
      var card = panel.querySelector("[data-cards]").lastElementChild, mid = tile.dataset.mid === undefined ? null : Number(tile.dataset.mid);
      card.querySelector("legend").textContent = tile.value;
      if (tile.dataset.juku === undefined) card.querySelector("[data-hint]").textContent = mid === null ? "目安はありません。月謝を入れてください。"
        : "目安 " + N.yen(Number(tile.dataset.lo), Number(tile.dataset.hi), true) + (tile.dataset.single === undefined ? "" : "(1つの記事だけ)");
      card.querySelector("[data-other]").hidden = mid !== null;
      if (tile.dataset.juku !== undefined) {       // 塾は、月謝の欄を学校の段階ごとの欄に取りかえる
        card.querySelector("[data-fee]").replaceWith($("ls-juku").content.cloneNode(true));
        card.querySelector("[data-other]").hidden = true;
      }
      var fees = list(card, "[data-fee]").map(function (box) {
        var ages = box.dataset.fee.split("-").map(Number), input = box.querySelector("input"), m = tile.dataset.mid, years = box.dataset.grades;
        if (m) input.value = Number(m).toLocaleString("ja-JP");
        if (m || years) input.dataset.guess = "1";
        var x = { box: box, input: input, years: years && years.split(",").map(Number), f: input.dataset.f, from: ages[0], to: ages[1] };
        var each = x.years && x.years.map(function (y, i) { return usual(x.years, i, i); });
        var range = each ? N.span(Math.min.apply(null, each), Math.max.apply(null, each))
          : m ? N.span(Number(tile.dataset.lo), Number(tile.dataset.hi)) : { min: 0, max: top, step: 500 };
        x.slide = N.slider(box.querySelector("[data-slide]"), range, function (n) {       // 数字の欄に入れる。合計は、この後の refresh が出す
          input.value = n.toLocaleString("ja-JP");
          if (input.dataset.guess) input.dataset.guess = "";
        });
        if (m) x.slide.mark(Number(tile.dataset.lo), Number(tile.dataset.hi));
        return x;
      });
      var fields = fees.map(function (x) { return x.f; }).concat(EXTRA);
      fields.forEach(function (f) {
        var err = card.querySelector('[data-err="' + f + '"]');
        err.id = ["ls-err", k, i, f].join("-");
        el(card, f).setAttribute("aria-describedby", err.id);
      });
      return { tile: tile, card: card, fees: fees, fields: fields };
    }) };
  });
  function grade(n) { return el(kids[0].rows[0].card, "from").options[n].textContent; }
  function checked(id) { return Number($(id).querySelector("input:checked").value); }

  function extra(card) { return EXTRA.some(function (f) { return el(card, f).value.trim() !== ""; }); }

  function refresh() {
    var n = checked("ls-count"), now = checked("ls-tabs");
    if (now > n) { now = n; tabs[n - 1].querySelector("input").checked = true; }
    $("ls-who").hidden = n === 1;
    var used = [];
    var data = kids.map(function (kid, k) {
      tabs[k].hidden = k >= n;
      kid.panel.hidden = k + 1 !== now;
            kid.panel.querySelector("[data-name]").hidden = n === 1;
      used[k] = kid.rows.filter(function (r) { r.card.hidden = !r.tile.checked; return r.tile.checked; });
      kid.panel.classList.toggle("off", k >= n || !used[k].length);      // 紙に出さない子
      kid.panel.querySelector("[data-fees]").hidden = !used[k].length;
      return used[k].map(function (r) {
        var c = { from: Number(el(r.card, "from").value), to: Number(el(r.card, "to").value) };
        EXTRA.forEach(function (f) { c[f] = el(r.card, f).value; });
        c.fees = r.fees.map(function (x) {
          x.box.hidden = x.to < c.from || x.from > c.to;
          if (x.years && !x.box.hidden) {       // まだ書きかえていない欄だけ、えらんだ学年の目安に合わせる
            var m = usual(x.years, Math.max(c.from, x.from) - x.from, Math.min(c.to, x.to) - x.from);
            x.box.querySelector("[data-hint]").textContent = "1か月の目安 " + N.yen(m, m, true);
            if (x.input.dataset.guess === "1") x.input.value = m.toLocaleString("ja-JP");
            x.slide.mark(m, m);
          }
          x.slide.show(x.input.value);
          return { f: x.f, text: x.input.value, guess: x.input.dataset.guess === "1", from: x.from, to: x.to };
        });
        r.card.querySelector("legend").textContent = el(r.card, "name").value.trim() || r.tile.value;
        r.card.querySelector("[data-has]").textContent = extra(r.card) ? "(入力あり)" : "";
        return c;
      });
    }).slice(0, n);
    var r = sum(data), bad = {};
    r.bad.forEach(function (b) { bad[b.join("-")] = true; });
    used.forEach(function (rows, k) {
      rows.forEach(function (row, i) {
        if (k < n) {
          var c = data[k][i], item = r.kids[k].items[i];
          row.card.querySelector("[data-years]").textContent = c.to - c.from + 1 + "年で " + N.yen(item.total, item.total, item.about);
        }
        row.fields.forEach(function (f) {
          var ng = !!bad[[k, i, f].join("-")];
          el(row.card, f).setAttribute("aria-invalid", ng ? "true" : "false");
          row.card.querySelector('[data-err="' + f + '"]').textContent = ng ? N.NG : "";
          if (ng && EXTRA.indexOf(f) >= 0) row.card.querySelector("details").open = true;
        });
      });
    });
    outs.forEach(function (p, k) {
      var kid = r.kids[k];
      p.hidden = k >= n || n === 1;
      if (kid) p.querySelector("b").textContent = kid.count ? N.yen(kid.total, kid.total, kid.about) : "—";
    });
    kids.forEach(function (kid, k) {
      var s = r.kids[k], p = kid.panel.querySelector("[data-peak]");
      p.hidden = !s || !s.count;
      if (p.hidden) return;
      var when = grade(s.peakFrom) + (s.peakTo > s.peakFrom ? "〜" + grade(s.peakTo) : "");
      p.querySelector("b").textContent = N.yen(s.peak, s.peak, s.about);
      p.querySelector("small").textContent = "いちばん多いとき(" + when + ")";
    });
    if ($("ls-goods")) {       // 習い事で使う物:だれかがえらんだ習い事の分だけ出す
      var names = {}, any = false;
      used.slice(0, n).forEach(function (rows) { rows.forEach(function (row) { names[row.tile.value] = true; }); });
      list($("ls-goods"), "[data-for]").forEach(function (li) { li.hidden = !names[li.dataset.for]; any = any || !li.hidden; });
      $("ls-goods").hidden = !any;
    }
    $("ls-total").textContent = r.count ? N.yen(r.total, r.total, r.about) : "—";
    $("ls-total-name").textContent = n === 1 ? "ぜんぶの合計" : "家族みんなの合計";
    var notes = [[r.bad, "読み取れない金額"], [r.noFee, "月謝が空の習い事"]].filter(function (x) { return x[0].length; }).map(function (x) {
      var who = x[0].map(function (b) { return b[0] + 1 + "人目"; }).filter(function (w, i, all) { return all.indexOf(w) === i; });
      return (n === 1 ? "" : who.join("・") + "に、") + x[1] + "があります。";
    });
    $("ls-error").textContent = notes.length ? notes.join("") + "0円で計算しています。" : "";
    $("ls-ask").textContent = r.count ? "" : "習い事をえらぶと、合計が出ます。";
  }
  root.addEventListener("input", function (e) {
    if (e.target.dataset.guess) e.target.dataset.guess = "";       // 書きかえた月謝は、目安ではなくなる
    refresh();
  });
  root.addEventListener("change", function (e) {
    var f = e.target.dataset.f;
    if (f === "from" || f === "to") {       // 始まりが終わりより後にならないように、もう片方を合わせる
      var card = e.target.closest(".tool-card"), a = el(card, "from"), b = el(card, "to");
      if (Number(a.value) > Number(b.value)) (f === "from" ? b : a).value = e.target.value;
    }
    refresh();
  });
  $("ls-print").addEventListener("click", function () { window.print(); });
  window.addEventListener("beforeprint", function () {       // 紙に、入れた金額が全部出るようにする
    kids.forEach(function (kid) { kid.rows.forEach(function (r) { if (extra(r.card)) r.card.querySelector("details").open = true; }); });
  });
  window.addEventListener("pageshow", refresh);       // 「戻る」で帰ってきたときに、画面と合計をそろえる
  refresh();
})();
