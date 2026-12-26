// 道具に共通の部品:入力の文字を数にする、金額の書き方をそろえる
(function (g) {
  "use strict";
  var MAX = 9999999;
  // 空は null、読み取れないものは NaN。全角の数字・カンマ・「円」は読み取る
  function parse(text) {
    var s = String(text).normalize("NFKC").replace(/[\s,円¥\\]/g, "");
    if (s === "") return String(text).trim() === "" ? null : NaN;
    return /^\d+$/.test(s) && Number(s) <= MAX ? Number(s) : NaN;
  }
  // 目安が入っていれば「約」、低いほうと高いほうが違えば「〜」
  function yen(lo, hi, about) {
    var f = function (n) { return n.toLocaleString("ja-JP"); };
    return (about ? "約" : "") + f(lo) + (hi !== lo ? "〜" + f(hi) : "") + "円";
  }
  var api = { parse: parse, yen: yen, NG: "金額を読み取れません。45000 のように、7けたまでの数字だけで入れてください。" };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else g.ToolNum = api;
})(this);
