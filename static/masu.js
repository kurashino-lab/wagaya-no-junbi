// ます計算メーカー。計算はこの端末の中だけ。保存も送信もしない
(function () {
  "use strict";
  // かけ算は「左 × 上」(左が段になる)、ひき算は「上 − 左」(上が10〜19なので、答えは0より小さくならない)
  function answer(kind, left, top) { return kind === "add" ? left + top : kind === "sub" ? top - left : left * top; }
  function shuffle(list, rnd) {
    var a = list.slice();
    for (var i = a.length - 1; i > 0; i--) { var j = Math.floor(rnd() * (i + 1)), t = a[i]; a[i] = a[j]; a[j] = t; }
    return a;
  }
  // 選んだ数から n 個。足りなければ全部を1回ずつ使ってからくり返す。くり返しの境目で同じ数がとなりに来ないようにする
  function pick(nums, n, rnd) {
    var out = [];
    while (out.length < n) {
      var next = shuffle(nums, rnd);
      if (nums.length > 1 && out.length && next[0] === out[out.length - 1]) next.push(next.shift());
      out = out.concat(next);
    }
    return out.slice(0, n);
  }
  function make(kind, lefts, tops, rows, cols, rnd) {
    var l = pick(lefts, rows, rnd), t = pick(tops, cols, rnd);
    return { left: l, top: t, cells: l.map(function (a) { return t.map(function (b) { return answer(kind, a, b); }); }) };
  }
  if (typeof module !== "undefined" && module.exports) { module.exports = { make: make, pick: pick }; return; }

  var root = document.querySelector("[data-masu]");
  if (!root) return;
  var $ = function (id) { return document.getElementById(id); };
  function kind() { return $("ms-kind").querySelector("input:checked"); }
  function numbers(box, range) {
    if (box.dataset.range === range) return;            // 数の範囲が同じなら、選んだ印を残す
    box.dataset.range = range;
    var r = range.split(",").map(Number);
    box.textContent = "";
    for (var n = r[0]; n <= r[1]; n++) {
      var label = document.createElement("label"), c = document.createElement("input");
      c.type = "checkbox"; c.value = n; c.checked = true;
      label.append(c, " " + n);
      box.append(label);
    }
  }
  function chosen(id) { return Array.prototype.map.call($(id).querySelectorAll("input:checked"), function (c) { return Number(c.value); }); }
  function draw(table, m, sign, withAnswer) {
    table.textContent = "";
    $("ms-sheets").classList.toggle("ms-wide", m.top.length > 5);
    var cell = function (tr, tag, text) { var c = document.createElement(tag); c.textContent = text; tr.append(c); return c; };
    var head = table.createTHead().insertRow();
    cell(head, "td", sign).className = "ms-sign";
    m.top.forEach(function (n) { cell(head, "th", n).scope = "col"; });
    var body = table.createTBody();
    m.left.forEach(function (n, i) {
      var tr = body.insertRow();
      cell(tr, "th", n).scope = "row";
      m.cells[i].forEach(function (v) { cell(tr, "td", withAnswer ? v : ""); });
    });
  }
  function refresh() {
    var k = kind(), size = $("ms-size").querySelector("input:checked").value.split(",").map(Number), lefts = chosen("ms-left"), tops = chosen("ms-top");
    var ok = lefts.length && tops.length;
    root.querySelectorAll(".ms-all").forEach(function (b) {
      var all = !$(b.dataset.for).querySelector("input:not(:checked)");
      b.textContent = all ? "全部外す" : "全部選ぶ";
      b.setAttribute("aria-label", (b.dataset.for === "ms-left" ? "左の数を" : "上の数を") + b.textContent);
    });
    $("ms-repeat").textContent = ok && (lefts.length < size[0] || tops.length < size[1])
      ? "選んだ数が表より少ないので、同じ数をくり返します。" + ((lefts.length < size[0] && size[0] > 5) || (tops.length < size[1] && size[1] > 5) ? "表の大きさを小さくすると、くり返しがへります。" : "") : "";
    $("ms-error").textContent = ok ? "" : (lefts.length ? "上の数" : "左の数") + "を、1つ以上選んでください。";
    $("ms-sheets").hidden = !ok;
    $("ms-print").disabled = $("ms-again").disabled = !ok;
    if (!ok) return;
    var m = make(k.value, lefts, tops, size[0], size[1], Math.random);
    var name = "ます計算 " + k.dataset.name + " " + size[0] * size[1] + "問";
    $("ms-title").textContent = name;
    $("ms-title-a").textContent = name + "(答え)";
    root.querySelectorAll(".ms-rule").forEach(function (p) { p.textContent = k.value === "sub" ? "上の数 − 左の数" : "左の数 " + k.dataset.sign + " 上の数"; });
    draw($("ms-q"), m, k.dataset.sign, false);
    draw($("ms-a"), m, k.dataset.sign, true);
  }
  function change() {
    var k = kind();
    numbers($("ms-left"), k.dataset.left);
    numbers($("ms-top"), k.dataset.top);
    $("ms-left-name").textContent = k.value === "mul" ? "左の数(何の段か)" : k.value === "sub" ? "左の数(ひく数)" : "左の数";
    $("ms-hint").textContent = k.value === "mul" ? "0のかけ算をまだ習っていないときは、左と上の0の印を外してください。" : "";
    root.querySelectorAll(".ms-guide").forEach(function (p) { p.hidden = p.dataset.kind !== k.value; });
    refresh();
  }
  function answers(open) {
    $("ms-answer").classList.toggle("ms-closed", !open);
    $("ms-show").setAttribute("aria-expanded", open);
    $("ms-show").textContent = open ? "答えをかくす" : "答えを見る";
  }
  $("ms-kind").addEventListener("change", change);
  $("ms-size").addEventListener("change", refresh);
  $("ms-left").addEventListener("change", refresh);
  $("ms-top").addEventListener("change", refresh);
  root.querySelectorAll(".ms-all").forEach(function (b) {
    b.addEventListener("click", function () {
      var boxes = $(b.dataset.for).querySelectorAll("input"), on = !!$(b.dataset.for).querySelector("input:not(:checked)");
      boxes.forEach(function (c) { c.checked = on; });
      refresh();
    });
  });
  $("ms-again").addEventListener("click", refresh);
  $("ms-show").addEventListener("click", function () { answers($("ms-answer").classList.contains("ms-closed")); });
  $("ms-print").addEventListener("click", function () { window.print(); });
  change();
})();
