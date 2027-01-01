// 読みものの動き:印を端末の中に残す/1つあたりの計算。どちらも外には送らない
(function () {
  "use strict";
  // --- トップの「入学・進級までの流れ」:2つの切りかえと、今の月の所の印(入学は10〜4月、進級は2〜4月だけ)---
  // 進級の3月は2つあるので、月の前半(3a)と後半(3b)で分ける
  var now = new Date(), month = String(now.getMonth() + 1);
  var half = month + (now.getDate() <= 15 ? "a" : "b");
  document.querySelectorAll("#flow li").forEach(function (li) {
    var m = li.dataset.m.split(",");
    if (m.indexOf(month) >= 0 || m.indexOf(half) >= 0) li.className = "now";
  });
  var tabs = Array.prototype.slice.call(document.querySelectorAll("#flow [data-show]"));
  function choose(name) {
    tabs.forEach(function (b) { b.setAttribute("aria-pressed", b.dataset.show === name ? "true" : "false"); });
    document.querySelectorAll("#flow [data-flow]").forEach(function (f) { f.hidden = f.dataset.flow !== name; });
  }
  if (tabs.length) {
    tabs[0].parentNode.hidden = false;
    document.getElementById("flow").className = "tabbed";
    tabs.forEach(function (b) { b.addEventListener("click", function () { choose(b.dataset.show); }); });
    choose(tabs[0].dataset.show);
  }

  var guide = document.querySelector("[data-guide]");
  if (!guide) return;

  // --- 印 ---
  var boxes = Array.prototype.slice.call(guide.querySelectorAll("input[data-name]"));
  var key = "checklist:" + guide.dataset.guide;
  var store = null, saved = [];
  try {                       // 保存できない設定のブラウザでは、最初の文(印は保存されず)のままにする
    store = window.localStorage;
    store.setItem(key + ":test", "1");
    store.removeItem(key + ":test");
  } catch (e) { store = null; }
  if (store && boxes.length) {
    try { saved = JSON.parse(store.getItem(key)) || []; } catch (e) { saved = []; }
    if (!Array.isArray(saved)) saved = [];
    document.getElementById("save-note").textContent =
      "印はこの端末のブラウザに残ります(ほかの端末には出ません)。";
  }
  function refresh() {
    var on = boxes.filter(function (b) { return b.checked; });
    document.getElementById("done").textContent = on.length;
    document.getElementById("clear").hidden = !on.length;
    return on.map(function (b) { return b.dataset.name; });
  }
  function save() {
    var names = refresh();
    if (store) { try { store.setItem(key, JSON.stringify(names)); } catch (e) { /* いっぱいのときは残さない */ } }
  }
  boxes.forEach(function (b) {
    b.checked = saved.indexOf(b.dataset.name) >= 0;
    b.addEventListener("change", save);
  });
  if (boxes.length) document.getElementById("progress").hidden = false;
  var clear = document.getElementById("clear"), label = clear && clear.textContent, timer = null;
  function disarm() { clearTimeout(timer); timer = null; clear.textContent = label; }
  if (clear) clear.addEventListener("click", function () {      // まちがえて押したときのため、2回押しで消す
    if (timer === null) {
      if (!boxes.some(function (b) { return b.checked; })) return;
      clear.textContent = "もう一度押すと消えます";
      timer = setTimeout(disarm, 4000);
      return;
    }
    disarm();
    boxes.forEach(function (b) { b.checked = false; });
    save();
  });
  if (boxes.length) refresh();

  // --- 1つあたり ---
  var sets = Array.prototype.slice.call(guide.querySelectorAll("[data-calc]"));
  if (!sets.length) return;
  function val(set, f) {
    var s = set.querySelector('[data-f="' + f + '"]').value;
    return s === "" ? null : Number(s);
  }
  var MAX = 9999999;
  // (値段+送料)÷ 数。まだ入れていないときは null、計算できない数字のときは NaN
  function per(set) {
    var bad = Array.prototype.some.call(set.querySelectorAll("input"), function (i) { return i.validity.badInput; });
    var p = val(set, "price"), s = val(set, "ship"), q = val(set, "qty");
    if (bad || [p, s, q].some(function (n) { return n !== null && !(n >= 0 && n <= MAX); }) || q === 0) return NaN;
    return p === null || q === null ? null : (p + (s || 0)) / q;
  }
  function yen(v, digits) {   // 四捨五入したときだけ「約」を付ける
    var k = Math.pow(10, digits), r = Math.round(v * k) / k;
    return (Math.abs(r - v) > 1e-9 ? "約" : "") + r.toLocaleString("ja-JP", { maximumFractionDigits: digits }) + "円";
  }
  function calc() {
    var r = sets.map(per);
    var known = r.filter(function (v) { return v !== null && !isNaN(v); });
    var digits = known.length && Math.min.apply(null, known) < 10 ? 2 : 1;   // AとBで桁をそろえる
    sets.forEach(function (set, i) {
      set.querySelector("output").textContent = r[i] === null || isNaN(r[i]) ? "—" : yen(r[i], digits);
    });
    var msg = "値段と数を入れてください。";
    var ng = ["A", "B"].filter(function (_, i) { return r[i] !== null && isNaN(r[i]); });
    if (ng.length) {
      msg = "商品" + ng.join("と") + "に、計算できない数字があります。値段と送料は0以上、数は0より大きい数を、7けたまでで入れてください。";
    } else if (known.length === 2) {
      var k = Math.pow(10, digits), d = Math.abs(r[0] - r[1]);
      var shown = Math.abs(Math.round(r[0] * k) - Math.round(r[1] * k)) / k;   // 画面の2つの数字の差に合わせる
      msg = d < 1e-9 ? "1つあたりは、AとBで同じです。"
        : shown === 0 ? "1つあたりは、AとBでほとんど同じです。"
        : "1つあたりは、商品" + (r[0] < r[1] ? "A" : "B") + "のほうが" + (Math.abs(shown - d) > 1e-9 ? "約" : "") + yen(shown, digits) + "低いです。";
    } else if (known.length === 1) {
      msg = "もう1つの商品も入れると、差が出ます。";
    }
    document.getElementById("calc-result").textContent = msg;
  }
  sets.forEach(function (set) { set.addEventListener("input", calc); });
  calc();
})();
