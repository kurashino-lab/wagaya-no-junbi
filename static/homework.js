// 宿題の日割り計画メーカー。計算はこの端末の中だけ。保存も送信もしない
(function () {
  "use strict";
  var DAY = 86400000, MAX_DAYS = 62, MAX_ROWS = 10, WEEK = "日月火水木金土";
  // "2026-12-24" → 日の番号。時差や夏時間で日がずれないよう、UTCで数える
  function toDay(s) {
    var m = /^(\d{4})-(\d\d)-(\d\d)$/.exec(s);
    return m ? Date.UTC(+m[1], +m[2] - 1, +m[3]) / DAY : null;
  }
  function label(d) { var t = new Date(d * DAY); return (t.getUTCMonth() + 1) + "/" + t.getUTCDate() + "(" + WEEK[t.getUTCDay()] + ")"; }
  function amount(text) {
    var s = String(text).normalize("NFKC").trim();
    return s === "" ? null : /^\d{1,4}$/.test(s) && +s > 0 ? +s : NaN;
  }
  // q: {start, end, spare, week:[曜日], offs:[日], rows:[{name, amount, unit}]} → {error} か {days:[{day, kind, items}]}
  function plan(q) {
    var a = toDay(q.start), b = toDay(q.end);
    if (a === null || b === null) return { error: "終わらせたい日と、始める日を入れてください。" };
    if (b < a) return { error: "終わらせたい日が、始める日より前になっています。" };
    if (b - a + 1 > MAX_DAYS) return { error: "作れる表は" + MAX_DAYS + "日分までです。日にちを短くしてください。" };
    var offs = q.offs.map(toDay), days = [];
    for (var d = a; d <= b; d++) {
      var rest = q.week.indexOf(new Date(d * DAY).getUTCDay()) >= 0 || offs.indexOf(d) >= 0;
      days.push({ day: d, kind: rest ? "rest" : "work", items: [] });
    }
    var work = days.filter(function (x) { return x.kind === "work"; });
    if (work.length <= q.spare) return { error: "宿題をする日がありません。休む日か、予備の日を減らしてください。" };
    if (q.spare) work.splice(-q.spare).forEach(function (x) { x.kind = "spare"; });
    if (!q.rows.length) return { error: "宿題をえらんでください。" };
    var n = work.length, split = q.rows.filter(function (r) { return r.unit !== "daily"; });
    q.rows.forEach(function (r) {
      if (r.unit === "daily") { work.forEach(function (x) { x.items.push(r.name); }); return; }
      // i 日目までに終わる量 = (量×i + ずらし) ÷ 日数 の切り捨て。最後の日にちょうど全部になる
      var shift = Math.floor((2 * split.indexOf(r) + 1) * n / (2 * split.length)), done = 0;
      work.forEach(function (x, i) {
        var next = Math.floor((r.amount * (i + 1) + shift) / n), c = next - done;
        if (c) x.items.push(r.name + " " + c + r.unit + (r.amount === 1 ? "" : "(" + (done + 1) + (c > 1 ? "〜" + next : "") + ")"));
        done = next;
      });
    });
    return { days: days, work: n };
  }
  if (typeof module !== "undefined" && module.exports) { module.exports = { plan: plan, label: label, amount: amount }; return; }

  var root = document.querySelector("[data-homework]");
  if (!root) return;
  var $ = function (id) { return document.getElementById(id); };
  var box = $("hw-rows"), tpl = $("hw-row"), offs = [], kinds = $("hw-kinds");
  function iso(plus) {
    var d = new Date();
    d.setDate(d.getDate() + plus);
    return [d.getFullYear(), ("0" + (d.getMonth() + 1)).slice(-2), ("0" + d.getDate()).slice(-2)].join("-");
  }
  $("hw-start").value = iso(0);
  $("hw-end").value = iso(13);

  function tile(row) { return Array.prototype.filter.call(kinds.querySelectorAll("input"), function (k) { return k.value === row.dataset.kind; })[0]; }
  function rows() { return Array.prototype.slice.call(box.children); }
  function get(row, f) { return row.querySelector('[data-f="' + f + '"]'); }
  function refresh() {
    var bad = 0, list = [];
    Array.prototype.forEach.call(kinds.querySelectorAll("input:checked"), function (k) {
      if (k.dataset.unit === "daily") list.push({ name: k.value, unit: "daily" });
    });
    rows().forEach(function (row) {
      var name = get(row, "name").value.trim(), unit = get(row, "unit").value, daily = unit === "daily", a = amount(get(row, "amount").value), msg = "";
      row.classList.toggle("daily", daily);
      if (daily) { if (name) list.push({ name: name, unit: unit }); else msg = "名前を入れてください。"; }
      else if (a !== null && isNaN(a)) msg = "量は、1から9999までの数字で入れてください。";
      else if (name && a === null) msg = "量を入れてください。";
      else if (!name && a !== null) msg = "名前を入れてください。";
      else if (name) list.push({ name: name, unit: unit, amount: a });
      if (msg) bad++;
      row.querySelector("[data-err]").textContent = msg;
    });
    var r = plan({ start: $("hw-start").value, end: $("hw-end").value, spare: Number($("hw-spare").value), offs: offs, rows: list,
      week: Array.prototype.filter.call(root.querySelectorAll(".hw-week input"), function (c) { return c.checked; }).map(function (c) { return Number(c.value); }) });
    $("hw-plan").hidden = $("hw-print").hidden = !!r.error;
    var from = toDay($("hw-start").value), to = toDay($("hw-end").value);
    var out = from === null || to === null ? 0 : offs.filter(function (s) { return toDay(s) < from || toDay(s) > to; }).length;
    $("hw-msg").textContent = bad && !list.length ? "" : r.error || "宿題をする日は" + r.work + "日です。";
    var warn = $("hw-warn").children;
    warn[0].textContent = bad ? "この計画に入っていない宿題が" + bad + "つあります。" : "";
    warn[1].textContent = bad ? "赤い字の所を直してください。" : "";      // 紙には出さない
    $("hw-off-warn").textContent = toDay($("hw-off").value) === null ? (out ? "計画の期間に入っていない休む日が" + out + "つあります。" : "") : "まだ休みに入っていません。「この日を休みにする」を押してください。";
    var body = $("hw-plan").tBodies[0];
    body.textContent = "";
    (r.days || []).forEach(function (x) {
      var tr = body.insertRow();
      tr.className = x.kind;
      tr.insertCell().textContent = label(x.day);
      var td = tr.insertCell();
      (x.kind === "rest" ? ["休み"] : x.kind === "spare" ? ["予備の日"] : x.items.length ? x.items : ["なし"]).forEach(function (t) {
        var p = document.createElement("div");
        p.textContent = (x.items.length ? "□\u00a0" : "") + t;     // 入力した文字は、文字としてだけ出す
        td.appendChild(p);
      });
    });
    $("hw-count-note").hidden = !box.querySelector("[data-kind]");
    var own = rows().filter(function (row) { return !row.dataset.kind; }).length;       // 自分で足した宿題だけを数える
    $("hw-add").disabled = own >= MAX_ROWS;
    $("hw-max").hidden = own < MAX_ROWS;
    rows().forEach(function (row) {
      var n = get(row, "name").value.trim() || "この宿題";
      row.querySelector('[data-step="-1"]').setAttribute("aria-label", n + "をへらす");
      row.querySelector('[data-step="1"]').setAttribute("aria-label", n + "をふやす");
      row.querySelector("[data-remove]").setAttribute("aria-label", n + "を消す");
    });
  }
  function showOffs() {
    var p = $("hw-offs");
    p.textContent = "";
    offs.sort().forEach(function (s) {
      var b = document.createElement("button");
      b.type = "button";
      b.textContent = label(toDay(s)) + " ×";
      b.setAttribute("aria-label", label(toDay(s)) + "を休む日から消す");
      b.addEventListener("click", function () { offs = offs.filter(function (o) { return o !== s; }); showOffs(); refresh(); $("hw-off").focus(); });
      p.appendChild(b);
    });
  }
  // kind があるのは、上のボタンで選んだ宿題(名前と数え方は決まっているので、変えるのは量だけ)
  function add(kind) {
    box.appendChild(tpl.content.cloneNode(true));
    var row = box.lastElementChild;
    if (kind) {
      row.dataset.kind = kind.value;
      get(row, "name").value = kind.value;
      get(row, "name").readOnly = true;
      get(row, "amount").value = kind.dataset.last || kind.dataset.amount;      // 選び直したときは、前に入れた数
      get(row, "amount").setAttribute("aria-label", kind.value + "の量(" + kind.dataset.unit + ")");
      get(row, "unit").value = kind.dataset.unit;
      get(row, "unit").tabIndex = -1;
    }
    refresh();
    if (!kind) get(row, "name").focus();
  }
  // 打っている途中の日付が入らないよう、ボタンか Enter で足す
  function addOff() {
    var v = $("hw-off").value;
    if (toDay(v) === null) { $("hw-off").focus(); return; }
    if (offs.indexOf(v) < 0) offs.push(v);
    $("hw-off").value = "";
    showOffs();
    refresh();
  }
  $("hw-off-add").addEventListener("click", addOff);
  $("hw-off").addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); addOff(); } });
  root.querySelector(".hw-form").addEventListener("input", refresh);
  root.querySelector(".hw-form").addEventListener("change", refresh);
  // 行を消すときは、上のボタンの印も外す
  function drop(row) {
    var k = tile(row);
    if (k) { k.checked = false; k.dataset.last = get(row, "amount").value; }
    row.remove();
  }
  kinds.addEventListener("change", function (e) {
    var k = e.target;
    if (k.dataset.unit !== "daily") {
      if (k.checked) add(k);
      else rows().forEach(function (row) { if (row.dataset.kind === k.value) drop(row); });
    }
    refresh();
  });
  box.addEventListener("click", function (e) {
    var b = e.target.closest("button");
    if (!b) return;
    var row = b.closest(".hw-row"), a = get(row, "amount");
    if (b.dataset.step) {
      var now = amount(a.value);
      a.value = Math.min(9999, Math.max(1, (now === null || isNaN(now) ? 0 : now) + Number(b.dataset.step)));
    } else {
      drop(row);
      $("hw-add").focus();
    }
    refresh();
  });
  $("hw-add").addEventListener("click", function () { add(null); });
  $("hw-print").addEventListener("click", function () { window.print(); });
  refresh();
})();
