// 準備しんだん。計算はこの端末の中だけ。答えは URL の # の後ろに入れる(# の後ろは、サーバーには送られない)
(function () {
  "use strict";
  var node = typeof module !== "undefined" && module.exports;
  var MAX_KIDS = 3, LEVELS = "lmh";
  // 答え(state)。null は、まだ答えていない
  //   kids:[{id, have}]/budget:0〜2/alone:true=きょうだいはもういない/told:[文字]/when:"now"か"all"/sew:true か false/bag:0〜2か"same"/lessons:[文字]
  function fresh() { return { kids: [], budget: null, alone: null, told: null, when: null, sew: null, bag: null, lessons: null }; }
  function stageOf(data, id) { return data.stages.filter(function (s) { return s.id === id; })[0]; }
  function codes(list) { return list.map(function (x) { return x.code; }); }
  function only(all, text) { return all.filter(function (c, i) { return text.indexOf(c) >= 0 && all.indexOf(c) === i; }); }

  // URL の文字。答えた分だけ入れる(例:1-ab.3_bm_wn)
  function encode(a) {
    var p = [a.kids.map(function (k) { return k.id + (k.have ? "-" + k.have.join("") : ""); }).join(".")];
    if (a.budget !== null) p.push("b" + LEVELS[a.budget]);
    if (a.alone) p.push("k");
    if (a.told) p.push("t" + a.told.join(""));
    if (a.when) p.push("w" + a.when[0]);
    if (a.sew !== null) p.push("s" + (a.sew ? "y" : "n"));
    if (a.bag !== null) p.push("r" + (a.bag === "same" ? "s" : LEVELS[a.bag]));
    if (a.lessons) p.push("n" + a.lessons.join(""));
    return p.join("_");
  }
  function decode(data, text) {
    var p = String(text).split("_"), a = fresh(), ok = true;
    a.kids = p[0].split(".").map(function (t) {
      var x = t.split("-"), s = stageOf(data, x[0]);
      if (!s || x.length > 2) { ok = false; return null; }
      return { id: s.id, have: x.length === 2 ? only(codes(s.buy), x[1]) : null };
    });
    if (!ok || a.kids.length > MAX_KIDS) return null;
    p.slice(1).forEach(function (t) {      // 知らない文字は、答えていないことにする
      var k = t.charAt(0), v = t.slice(1), level = v.length === 1 ? LEVELS.indexOf(v) : -1;
      if (k === "b" && level >= 0) a.budget = level;
      if (k === "k") a.alone = true;
      if (k === "t") a.told = only(codes(pool(data, a, "told")), v);
      if (k === "w" && (v === "n" || v === "a")) a.when = v === "n" ? "now" : "all";
      if (k === "s" && (v === "y" || v === "n")) a.sew = v === "y";
      if (k === "r" && (v === "s" || level >= 0)) a.bag = v === "s" ? "same" : level;
      if (k === "n") a.lessons = only(codes(data.lessons), v);
    });
    return a;
  }
  // もうある物をのぞいて、印(told・wait・sew・own)のある品目。同じ品目は1つにする
  function pool(data, a, mark) {
    var out = [];
    a.kids.forEach(function (k) {
      stageOf(data, k.id).buy.forEach(function (b) {
        if (b[mark] && (k.have || []).indexOf(b.code) < 0 && codes(out).indexOf(b.code) < 0) out.push(b);
      });
    });
    return out;
  }
  // 学年やもうある物を直したあと、「園や学校で用意」に今はない品目を残さない
  function tidy(data, a) {
    var now = codes(pool(data, a, "told"));
    if (a.told) a.told = now.length ? a.told.filter(function (c) { return now.indexOf(c) >= 0; }) : null;
    return a;
  }
  // i 番目の子(0から)を、その年れい・学年にする。id が null なら、その子を外して後ろをつめる
  function setKid(a, i, id) {
    if (id === null) { a.kids.splice(i, 1); a.alone = true; return; }
    if (a.kids[i] && a.kids[i].id === id) return;
    if (i && !a.kids[i]) a.alone = null;
    a.kids[i] = { id: id, have: null };
    a.told = null;      // 品目が変わるので、もう一度聞く
  }
  function price(b, a) {      // [低いほう, 高いほう]。予算をえらぶ前は幅のまま
    var t = b.tiers, level = b.own && typeof a.bag === "number" ? a.bag : a.budget;
    if (t.length === 1) return [t[0], t[0]];
    return level === null ? [t[0], t[2]] : [t[level], t[level]];
  }
  function result(data, a) {
    var total = [0, 0], count = 0, kids = a.kids.map(function (k) {
      var s = stageOf(data, k.id), have = k.have || [], sum = [0, 0], r = { stage: s, buy: [], told: [], sew: [], wait: [], have: have.length };
      s.buy.forEach(function (b) {
        if (have.indexOf(b.code) >= 0) return;
        if (b.told && a.told && a.told.indexOf(b.code) >= 0) { r.told.push(b); return; }
        if (b.sew && a.sew) { r.sew.push(b); return; }
        if (b.wait && a.when === "now") { r.wait.push(b); return; }
        var yen = price(b, a);
        sum = [sum[0] + yen[0], sum[1] + yen[1]];
        r.buy.push({ item: b, yen: yen });
      });
      total = [total[0] + sum[0], total[1] + sum[1]]; count += r.buy.length;
      r.sum = sum;
      return r;
    });
    var ids = a.kids.map(function (k) { return k.id; });
    return {
      kids: kids, total: total, count: count, wait: kids.reduce(function (n, k) { return n + k.wait.length; }, 0),
      type: data.types.filter(function (t) { return count >= t.min; }).pop(),
      next: data.next.filter(function (n) { return n["for"].some(function (i) { return ids.indexOf(i) >= 0; }); }),
      lessons: data.lessons.filter(function (x) { return (a.lessons || []).indexOf(x.code) >= 0; })
    };
  }
  // 今の答えで出す問いの順番。need = 最初に聞く3つ。done = 答えたか。関係のない問いは出さない
  function questions(data, a) {
    var q = [{ key: "stage", need: true, done: a.kids.length > 0 }];
    if (!a.kids.length) return q.concat({ key: "have0", need: true, done: false }, { key: "budget", need: true, done: false });
    var left = a.kids.some(function (k) { return !k.have || k.have.length < stageOf(data, k.id).buy.length; });
    q.push({ key: "have0", need: true, done: !!a.kids[0].have });
    if (left || a.budget !== null) q.push({ key: "budget", need: true, done: a.budget !== null });
    for (var i = 1; i < MAX_KIDS && i <= a.kids.length; i++) {
      q.push({ key: "kid" + i, done: a.kids.length > i || !!a.alone });
      if (a.kids.length > i) q.push({ key: "have" + i, done: !!a.kids[i].have });
    }
    if (pool(data, a, "told").length) q.push({ key: "told", done: !!a.told });
    if (pool(data, a, "wait").length) q.push({ key: "when", done: !!a.when });
    if (pool(data, a, "sew").some(function (b) { return !(b.wait && a.when === "now"); })) q.push({ key: "sew", done: a.sew !== null });
    if (pool(data, a, "own").length) q.push({ key: "bag", done: a.bag !== null });
    q.push({ key: "lessons", done: !!a.lessons });
    return q;
  }
  // 前の結果との差の文
  function note(was, r) {
    var d = was ? r.count - was.count : 0, yen = was ? r.total[1] - was.total[1] : 0;
    if (d) return Math.abs(d) + "こ " + (d < 0 ? "へりました" : "ふえました");
    if (was && r.total[1] - r.total[0] < was.total[1] - was.total[0]) return "金額が絞れました";
    return yen ? "約" + Math.abs(yen).toLocaleString("ja-JP") + "円 " + (yen < 0 ? "へりました" : "ふえました") : "";
  }
  // 絵を山の形に積む:下の段ほど多い。戻り値は上の段から
  function pile(icons, max) {
    var list = icons.slice(0, max), rows = [], w = Math.ceil((Math.sqrt(8 * list.length + 1) - 1) / 2);
    while (list.length) { rows.unshift(list.splice(0, Math.max(1, w))); w -= 1; }
    return rows;
  }
  if (node) { module.exports = { encode: encode, decode: decode, result: result, questions: questions, tidy: tidy, setKid: setKid, note: note, pile: pile }; return; }

  var root = document.querySelector("[data-shindan]");
  if (!root) return;
  var data = JSON.parse(document.getElementById("sd-data").textContent);
  var body = document.getElementById("sd-body"), base = root.dataset.root, yen = function (v) { return v[1] ? window.ToolNum.yen(v[0], v[1], true) : "0円"; };
  var about = root.querySelector(".sd-about"), state, now, seen, guest = false;

  function el(tag, attrs) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { if (attrs[k] !== null) e.setAttribute(k, attrs[k]); });
    Array.prototype.slice.call(arguments, 2).forEach(function (c) { if (c) e.appendChild(typeof c === "string" ? document.createTextNode(c) : c); });
    return e;
  }
  function on(e, f) { e.addEventListener("click", f); return e; }
  // 品目の絵:絵文字か、自作の絵(英字の名前)
  function icon(name) { return /^[a-z]+$/.test(name) ? el("img", { src: base + "static/chara/" + name + ".svg", width: 28, height: 28, alt: "" }) : document.createTextNode(name); }
  function phrases(list, gap) {       // ことばの途中で折り返さない
    var f = document.createDocumentFragment();
    list.forEach(function (w) { f.appendChild(el("span", { "class": "nb" }, w)); if (gap) f.appendChild(document.createTextNode(gap)); });
    return f;
  }
  function phrase(text) { return phrases(text.split(" "), " "); }
  function show(nodes, focus) {
    body.textContent = "";
    nodes.forEach(function (n) { if (n) body.appendChild(n); });
    if (focus) {
      var h = body.querySelector("h2");
      h.focus({ preventScroll: true });
      if (body.getBoundingClientRect().top < 0 || h.getBoundingClientRect().bottom > window.innerHeight / 2) body.scrollIntoView({ block: "start" });
    }
  }

  // --- しつもん ---
  function keep(q) {      // 答えるたびに URL に入れる。ほかのページから戻ったときや再読み込みで、続きから始められる
    history.replaceState({ own: 1, q: q }, "", state.kids.length ? "#a=" + encode(state) : location.pathname);
  }
  function list() { return questions(data, state); }
  function find(key) { return list().map(function (q) { return q.key; }).indexOf(key); }
  function open(key, still) {
    now = key; guest = false; about.hidden = true;
    keep(key);
    ask[key.replace(/\d/, "")](Number(key.slice(-1)) || 0, !still);
  }
  function forward() {
    tidy(data, state);      // 次の、まだ答えていない問いへ。なければ結果へ
    var at = find(now), next = list().filter(function (q, i) { return i > at && !q.done; })[0];
    if (next) open(next.key); else finish();
  }
  function back() { seen = null; tidy(data, state); open(list()[find(now) - 1].key); }

  // いまのところの数と金額。答えるたびに、前との差を出す
  function bar() {
    var box = el("div", { "class": "sd-now" }), text = el("p", { "aria-live": "polite" });
    box.appendChild(text);
    box.appendChild(on(el("button", { type: "button" }, "ここまでで結果を見る"), finish));
    box.update = function () {
      var r = result(data, state), diff = note(seen, r);
      text.textContent = "";
      text.appendChild(el("span", {}, "いまのところ ", diff ? el("em", {}, diff) : null));
      text.appendChild(el("span", {}, el("b", {}, r.count + "こ"), " ", el("b", {}, yen(r.total))));
    };
    box.update();
    return box;
  }
  function question(title, note, content, focus, next) {
    var qs = list(), i = find(now), q = qs[i], same = qs.filter(function (x) { return !!x.need === !!q.need; });
    var step = (q.need ? "しつもん " : "もっと絞る ") + (same.indexOf(q) + 1) + " / " + same.length;
    var live = state.kids.length ? bar() : null;
    var foot = el("div", { "class": "sd-foot" },
      i ? on(el("button", { type: "button", "class": "sd-back" }, "← 1つ前にもどる"), back) : null,
      q.need || next ? null : on(el("button", { type: "button", "class": "sd-back" }, "とばす →"), leave));
    show([live, el("section", { "class": "sd-q" },
      el("p", { "class": "sd-step" }, step, q.need ? null : el("span", {}, "とばせます")),
      el("h2", { tabindex: "-1" }, phrase(title)),
      note ? el("p", { "class": "guide-note" }, note) : null, content, foot,
      i ? null : el("p", { "class": "guide-note" }, "答えは、保存も送信もしません。"))], focus);
    return live;
  }
  function leave() { seen = state.kids.length ? result(data, state) : null; forward(); }
  // 答えを入れて次へ。前の数を覚えてから変える
  function answer(change) { seen = state.kids.length ? result(data, state) : null; change(); forward(); }
  function options(items, two, picked, choose) {
    var box = el("div", { "class": "sd-opts" + (two ? " two" : "") });
    items.forEach(function (o, i) {
      box.appendChild(on(el("button", { type: "button", "class": "sd-opt", "aria-pressed": picked === i ? "true" : "false" },
        el("i", { "aria-hidden": "true" }, icon(o.icon)), el("span", {}, el("b", {}, o.name), o.text ? el("small", {}, o.text) : null)), function () { answer(function () { choose(i); }); }));
    });
    return box;
  }
  function stages() {
    return data.stages.map(function (s) { var m = /^(.+)\((.+)\)$/.exec(s.name); return { name: m ? m[1] : s.name, text: m ? m[2] : "", icon: s.icon }; });
  }
  var ids = data.stages.map(function (s) { return s.id; });
  // いくつでもえらべる問い。words(数) は、次へのボタンの文
  function tiles(title, note, items, start, words, set, focus) {
    var picked = (start || []).slice(), box = el("div", { "class": "tiles" }), live;
    var first = result(data, state);      // 開いたときは前の問いとの差、えらび始めたら、この問いでの差を出す
    var next = on(el("button", { type: "button", "class": "big" }), function () { seen = first; set(picked); forward(); });
    function label() { next.textContent = words(picked.length); }
    items.forEach(function (b) {
      var c = el("input", { type: "checkbox", autocomplete: "off" });
      c.checked = picked.indexOf(b.code) >= 0;
      c.addEventListener("change", function () {
        picked = picked.filter(function (x) { return x !== b.code; });
        if (c.checked) picked.push(b.code);
        seen = first; set(picked); label(); live.update(); keep(now);
      });
      box.appendChild(el("label", { "class": "tile" }, c, el("i", { "aria-hidden": "true" }, icon(b.icon)), el("span", {}, b.name.replace("付き", "付き\u200b"))));
    });
    label();
    live = question(title, note, el("div", {}, box, el("p", { "class": "tool-buttons sd-next" }, next)), focus, true);
  }
  var ask = {
    stage: function (i, focus) {
      question("4月からは?", "きょうだいの分は、あとで足せます。", options(stages(), true, state.kids.length ? ids.indexOf(state.kids[0].id) : null, function (j) { setKid(state, 0, ids[j]); }), focus);
    },
    have: function (i, focus) {
      var k = state.kids[i], s = stageOf(data, k.id);
      tiles((i ? (i + 1) + "人目の " : "") + "もう ある物は?", s.short + "の物です。お下がりや、まだ使える物をえらびます(いくつでも)。", s.buy, k.have,
        function (n) { return n ? "えらんだ" + n + "こは買わない → 次へ" : "どれもない → 次へ"; }, function (v) { k.have = v.slice(); }, focus);
    },
    budget: function (i, focus) {
      question("予算の 感じは?", "目安の金額のどのあたりで計算するかを決めます。", options(data.budgets, false, state.budget, function (j) { state.budget = j; }), focus);
    },
    kid: function (i, focus) {
      var none = { name: i === 1 ? "いない" : "もういない", icon: "🙅" };
      question("きょうだいの 分も 足す?", (i + 1) + "人目の、4月からの年れい・学年をえらびます。", options([none].concat(stages()), true,
        state.kids[i] ? ids.indexOf(state.kids[i].id) + 1 : state.alone ? 0 : null, function (j) {
          setKid(state, i, j ? ids[j - 1] : null);
        }), focus);
    },
    told: function (i, focus) {
      tiles("園や学校で 用意すると 聞いた物は?", "借りる、まとめて注文する、使わない、と分かっている物をえらびます(いくつでも)。", pool(data, state, "told"), state.told,
        function (n) { return n ? "えらんだ" + n + "こを外す → 次へ" : "まだ分からない → 次へ"; }, function (v) { state.told = v.slice(); }, focus);
    },
    when: function (i, focus) {
      question("いつの 分を 見る?", null, options([{ name: "ぜんぶ", text: "説明会や案内のあとに買う物も入れる", icon: "📋" }, { name: "いま 用意できる物だけ", text: "説明会や学校の案内を待つ物は、分けて出す", icon: "🛒" }], false,
        state.when === null ? null : state.when === "now" ? 1 : 0, function (j) { state.when = j ? "now" : "all"; }), focus);
    },
    sew: function (i, focus) {
      question("袋は 作る?", "手さげ袋や上ばきの袋などです。", options([{ name: "買う", icon: "🛍️" }, { name: "自分で作る", text: "合計から外す(材料のお金は入りません)", icon: "🧵" }], false, state.sew === null ? null : state.sew ? 1 : 0, function (j) { state.sew = !!j; }), focus);
    },
    bag: function (i, focus) {
      var b = pool(data, state, "own")[0], same = { name: "ほかの物と同じ", text: state.budget === null ? "予算はまだ決めない" : "「" + data.budgets[state.budget].name + "」のまま", icon: "👌" };
      question(b.name + "だけ 予算を 分ける?", "いちばん金額が大きい物です。", options([same].concat(data.budgets.map(function (x, j) { return { name: x.name, text: yen([b.tiers[j], b.tiers[j]]), icon: x.icon }; })), false,
        state.bag === null ? null : state.bag === "same" ? 0 : state.bag + 1, function (j) { state.bag = j ? j - 1 : "same"; }), focus);
    },
    lessons: function (i, focus) {
      tiles("気になる 習い事は?", "月謝の目安を、結果の下に出します。買う物の合計には入れません。", data.lessons, state.lessons,
        function (n) { return n ? n + "つの月謝も見る → 結果へ" : "なし → 結果へ"; }, function (v) { state.lessons = v.slice(); }, focus);
    }
  };

  // --- 結果 ---
  function finish() {
    guest = false; now = null;
    tidy(data, state);
    // タイプ別のページにいるときは、場所も今の結果のタイプに合わせる(URL を写して送っても、カードの絵が合うように)
    var here = data.types.reduce(function (p, t) { return p.replace("/shindan/" + t.slug + "/", "/shindan/*/"); }, location.pathname);
    history.replaceState({ own: 1, q: null }, "", here.replace("*", result(data, state).type.slug) + "#a=" + encode(state));
    draw(true);
  }
  function shareUrl(r) { return root.dataset.url + r.type.slug + "/#a=" + encode(state); }
  function family() { return state.kids.map(function (k) { return stageOf(data, k.id).short; }).join("・"); }
  function bought(r) { return r.kids.reduce(function (a, k) { return a.concat(k.buy.map(function (b) { return b.item.icon; })); }, []); }
  function draw(focus) {
    var r = result(data, state), heap = el("div", { "class": "sd-heap", "aria-hidden": "true" });
    pile(bought(r), 28).forEach(function (row) { var line = el("div"); row.forEach(function (x) { line.appendChild(el("span", {}, icon(x))); }); heap.appendChild(line); });
    heap.appendChild(el("img", { "class": "sd-hari", src: base + "static/chara/" + (r.count ? "hari" : "hari_happy") + ".svg", width: 110, height: 110, alt: "" }));
    var msg = el("p", { "class": "guide-note", role: "status" });
    var card = el("section", { "class": "sd-card" },
      el("p", { "class": "sd-step" }, guest ? "送られてきた結果" : "わが家は"),
      el("h2", { tabindex: "-1" }, phrase(r.type.name)),
      el("p", { "class": "sd-family" }, family()), heap,
      el("p", { "class": "sd-sum" }, el("span", {}, "買う物 ", el("b", {}, r.count + "こ")), el("span", {}, "目安 ", el("b", {}, yen(r.total)))),
      !r.count ? null : el("p", { "class": "sd-level" }, state.budget === null ? "予算はまだえらんでいないので、低いほう〜高いほうの幅です" : "予算:" + data.budgets[state.budget].name + "(" + data.budgets[state.budget].text + ")" + (typeof state.bag === "number" && r.kids.some(function (k) { return k.buy.some(function (b) { return b.item.own; }); }) ? "、ランドセルは" + data.budgets[state.bag].name : "")),
      r.wait ? el("p", { "class": "sd-level" }, "ほかに、説明会や案内のあとに " + r.wait + "こ") : null,
      el("p", { "class": "sd-talk" }, el("b", {}, "のせはり"), phrase(r.type.boke)),
      el("p", { "class": "sd-talk" }, el("b", {}, "チェックリス"), phrase(r.type.tsukkomi)));
    var buttons = guest
      ? el("p", { "class": "tool-buttons" }, on(el("button", { type: "button", "class": "big" }, "自分の家でやってみる"), restart))
      : el("div", {}, el("p", { "class": "tool-buttons" },
          on(el("button", { type: "button", "class": "big" }, "結果を送る"), function () { send(r, msg); }),
          on(el("button", { type: "button" }, "画像を保存"), function () { picture(r, msg); })), el("p", { "class": "guide-note" }, "送ると、えらんだ答え(年れい・学年、買う物、予算など)も相手に見えます。"), msg);
    var nodes = [card, more(), buttons];
    r.kids.forEach(function (k, i) { nodes.push(kid(k, i, r.kids.length)); });
    if (r.lessons.length) nodes.push(el("section", {}, el("h2", {}, "気になる習い事の月謝"),
      el("p", { "class": "guide-note" }, "買う物の合計には入っていません。"),
      el("ul", { "class": "sd-fees" }, fees(r.lessons)),
      el("p", { "class": "guide-note" }, "続けたときの合計と、金額の出どころは、", el("a", { href: base + "lessons/" }, "習い事の総額シミュレーター"), "で見られます。")));
    nodes.push(el("h2", { "class": "no-print" }, "次に見る所"));
    var cards = el("nav", { "class": "cards", "aria-label": "次に見る所" });
    r.next.forEach(function (n) {
      cards.appendChild(el("a", { "class": "card " + n.color, href: base + n.href }, el("span", { "class": "ic", "aria-hidden": "true" }, n.icon), el("b", {}, n.name), el("span", {}, n.text)));
    });
    nodes.push(cards);
    if (!guest) nodes.push(el("p", { "class": "tool-buttons" },
      on(el("button", { type: "button" }, "最初からやり直す"), restart)));
    about.hidden = false;
    show(nodes, focus);
  }
  function lines(title, list) {
    return list.length ? el("p", { "class": "sd-rest" }, el("b", {}, title), phrases(list.map(function (x, i) { return x.name + (x.price === "値段も案内で" ? "" : "(" + x.price + ")") + (i < list.length - 1 ? "、" : ""); }))) : null;
  }
  function kid(k, i, n) {
    var list = el("ul", { "class": "checklist sd-list" }), started = k.buy.some(function (b) { return b.item.start; });
    k.buy.forEach(function (b) {
      var x = b.item;
      list.appendChild(el("li", {}, el("div", { "class": "row-top" },
        el("span", { "class": "entry-name plain" }, el("span", { "class": "ic", "aria-hidden": "true" }, icon(x.icon)), " " + x.name),
        x.url && !guest ? el("a", { "class": "entry-link", href: x.url, rel: "sponsored noopener", target: "_blank" }, el("span", { "class": "visually-hidden" }, x.word + "を"), "楽天市場で探す") : null),
        el("p", { "class": "facts plain" }, (x.what ? x.what + " " : "") + yen(b.yen) + (x.start ? "(" + x.start + ")" : ""))));
    });
    return el("section", { "class": "guide-group" },
      el("h2", {}, (n > 1 ? (i + 1) + "人目 " : "") + k.stage.name + "の買う物"),
      el("p", { "class": "guide-note" }, k.buy.length ? k.buy.length + "こで " + yen(k.sum) + (k.have ? "(もうある物 " + k.have + "こは入れていません)" : "") : "いま買う物はありません。"),
      started ? el("p", { "class": "guide-note" }, "「〜年生ごろ」とある物は、使い始める学年の目安です。学校でまとめて注文したり、借りたりすることがあります。案内を見てから買います。") : null,
      k.buy.length ? list : null,
      k.sew.length ? el("p", { "class": "sd-rest" }, el("b", {}, "自分で作る物(材料のお金は合計に入っていません)"), phrases(k.sew.map(function (x) { return x.name; })), " 作り方の本は", el("a", { href: base + "guides/nyuen/" }, "入園準備"), "のページで探せます。") : null,
      lines("説明会や案内を待つ物(合計に入っていません)", k.wait),
      lines("園や学校で用意する・使わない物(まとめて注文するお金は、合計に入っていません)", k.told.map(function (x) { return { name: x.name, price: "値段も案内で" }; })),
      lines("ほかに用意する物(合計に入っていません)", k.stage.other),
      lines("案内を見てから決める物(合計に入っていません)", k.stage.later));
  }
  function fees(items) {
    var f = document.createDocumentFragment();
    items.forEach(function (x) { f.appendChild(el("li", {}, el("i", { "aria-hidden": "true" }, icon(x.icon)), el("b", {}, x.name), el("span", {}, "月 " + yen([x.lo, x.hi])))); });
    return f;
  }
  // 「もっと絞る」と、えらんだ答え(押すと、その問いに戻って直せる)
  function more() {
    if (guest) return null;
    var qs = list(), rest = qs.filter(function (q) { return !q.done; }), box = el("div", { "class": "sd-answers" });
    var kid = function (i) { return stageOf(data, state.kids[i].id).short; }, some = function (v, yes, no) { return v.length ? yes.replace("*", v.length) : no; };
    var say = {
      stage: function () { return "4月から:" + kid(0); },
      have: function (i) { return (i ? (i + 1) + "人目の" : "") + "もうある物:" + some(state.kids[i].have, "*こ", "なし"); },
      budget: function () { return "予算:" + data.budgets[state.budget].name; },
      kid: function (i) { return state.kids[i] ? (i + 1) + "人目:" + kid(i) : "きょうだい:" + (i > 1 ? "もういない" : "なし"); },
      told: function () { return "園や学校で用意:" + some(state.told, "*こ", "まだ分からない"); },
      when: function () { return state.when === "now" ? "いま用意できる物だけ" : "ぜんぶの時期"; },
      sew: function () { return "袋:" + (state.sew ? "作る" : "買う"); },
      bag: function () { return "ランドセル:" + (state.bag === "same" ? "ほかと同じ" : data.budgets[state.bag].name); },
      lessons: function () { return "習い事:" + some(state.lessons, "*つ", "なし"); }
    };
    qs.forEach(function (q) {
      if (q.done) box.appendChild(on(el("button", { type: "button", "aria-label": say[q.key.replace(/\d/, "")](Number(q.key.slice(-1)) || 0) + "。答えを直す" }, say[q.key.replace(/\d/, "")](Number(q.key.slice(-1)) || 0) + " ✎"), function () { seen = null; open(q.key); }));
    });
    return el("div", { "class": "no-print" },
      rest.length ? el("p", { "class": "tool-buttons" }, on(el("button", { type: "button", "class": "big sd-more" }, "もっと絞る(あと" + rest.length + "問)"), function () { seen = null; open(rest[0].key); })) : null,
      el("p", { "class": "guide-note" }, "えらんだ答え(押すと直せます)"), box);
  }
  function restart(still) {
    state = fresh(); seen = null;
    open("stage", still === true);
  }
  function words(r) { return "わが家は「" + r.type.name.replace(" ", "") + "」。買う物 " + r.count + "こ、目安 " + yen(r.total) + (r.wait ? "、案内のあとに" + r.wait + "こ" : "") + "(" + family() + ")"; }
  function send(r, msg) {
    var url = shareUrl(r), text = words(r);
    if (navigator.share) { navigator.share({ title: "わが家の準備しんだん", text: text, url: url }).catch(function () { /* やめたとき */ }); return; }
    var copied = navigator.clipboard ? navigator.clipboard.writeText(text + "\n" + url) : Promise.reject();
    copied.then(function () { msg.textContent = "結果の文とURLをコピーしました。"; },
                function () { msg.textContent = "コピーできませんでした。このURLを使ってください:" + url; });
  }
  // 結果の画像(1080x1080)。この端末の中で描く
  function picture(r, msg) {
    var W = 1080, c = el("canvas", { width: W, height: W }), g = c.getContext("2d");
    var font = function (px) { return "900 " + px + "px " + getComputedStyle(document.body).fontFamily; };
    var icons = bought(r), rows = pile(icons, 28), need = {};
    icons.concat("hari", "hari_happy").forEach(function (x) { if (/^[a-z_]+$/.test(x)) need[x] = true; });
    Promise.all(Object.keys(need).map(function (x) {
      return new Promise(function (ok, ng) { var i = new Image(300, 300); i.onload = function () { need[x] = i; ok(); }; i.onerror = ng; i.src = base + "static/chara/" + x + ".svg"; });
    })).then(function () {
      function text(s, y, px, color) {
        g.font = font(px);
        while (g.measureText(s).width > W - 120) { px -= 2; g.font = font(px); }
        g.fillStyle = color; g.fillText(s, W / 2, y);
      }
      g.fillStyle = "#fff3e2"; g.fillRect(0, 0, W, W);
      g.strokeStyle = "#1d2433"; g.lineWidth = 20; g.strokeRect(10, 10, W - 20, W - 20);
      g.textAlign = "center"; g.textBaseline = "middle";
      text("わが家の準備しんだん", 84, 38, "#6d5647");
      text(r.type.name.replace(" ", ""), 168, 92, "#1d2433");
      text(family(), 246, 38, "#a34a0c");
      var hari = r.count ? 250 : 460, floor = 820, cell = Math.min(76, (floor - hari * 0.98 - 290) / Math.max(1, rows.length));
      g.drawImage(need[r.count ? "hari" : "hari_happy"], W / 2 - hari / 2, floor - hari, hari, hari);
      rows.forEach(function (row, i) {
        var y = floor - hari * 0.98 - (rows.length - i - 0.5) * cell;
        row.forEach(function (x, j) {
          var cx = W / 2 + (j - (row.length - 1) / 2) * cell * 1.1;
          if (need[x]) g.drawImage(need[x], cx - cell * 0.42, y - cell * 0.42, cell * 0.84, cell * 0.84);
          else { g.font = font(cell * 0.76); g.fillStyle = "#1d2433"; g.fillText(x, cx, y); }
        });
      });
      text("買う物 " + r.count + "こ  目安 " + yen(r.total), r.wait ? 874 : 890, 66, "#1d2433");
      if (r.wait) text("ほかに、説明会や案内のあとに " + r.wait + "こ", 944, 32, "#a34a0c");
      text("わが家のじゅんび  " + root.dataset.url.replace(/^https:\/\/|\/$/g, ""), 990, 30, "#6d5647");
      c.toBlob(function (blob) {
        var a = el("a", { href: URL.createObjectURL(blob), download: "junbi-shindan.png" });
        document.body.appendChild(a); a.click(); a.remove();
        setTimeout(function () { URL.revokeObjectURL(a.href); }, 60000);
        msg.textContent = "結果の画像を保存しました。";
      });
    }).catch(function () { msg.textContent = "画像を作れませんでした。"; });
  }

  function load() {
    var m = /^#a=(.+)$/.exec(location.hash), a = m && decode(data, m[1]), mine = history.state && history.state.own;
    if (!a) { restart(true); return; }
    state = a; seen = null;
    guest = !mine;      // 自分で出した結果に「戻る」や再読み込みで来たときは、自分の結果のまま
    if (mine && history.state.q && find(history.state.q) >= 0) open(history.state.q, true); else draw(false);
  }
  window.addEventListener("hashchange", load);
  load();
})();
