/* The page's texts in the reader's language: the same small part of ICU
 * MessageFormat as rapid_mmm/i18n.py, and the same number formats.
 * tests/test_languages.py runs this file under Node and holds the two
 * equal. Change both together. */
(function (root) {
  "use strict";

  function fail(what, s) { throw new Error(what + " in the message " + JSON.stringify(s)); }

  // i18n._parse: strings, ["arg", name, mods], ["#"], ["plural"|"select", name, branches]
  function parse(s) {
    var i = 0;
    function word() {
      var m = /^\s*(\w+)\s*/.exec(s.slice(i));
      if (!m) fail("a name is missing", s);
      i += m[0].length;
      return m[1];
    }
    function nodes(nested, plural) {
      var out = [], plain = "";
      function flush() { if (plain) { out.push(plain); plain = ""; } }
      while (i < s.length) {
        var ch = s[i];
        if (ch === "}") {
          if (!nested) fail("unbalanced }", s);
          flush();
          return out;
        }
        if (ch === "#" && plural) { flush(); out.push(["#"]); i++; }
        else if (ch === "{") { flush(); i++; out.push(placeholder(plural)); }
        else { plain += ch; i++; }
      }
      if (nested) fail("a branch isn't closed", s);
      flush();
      return out;
    }
    function placeholder(plural) {
      var name = word(), mods = [];
      while (s[i] === ",") {
        i++;
        var w = word();
        if (w === "plural" || w === "select") {
          if (s[i] !== ",") fail("can't read " + name, s);
          i++;
          var branches = {}, b;
          while ((b = /^\s*(=\d+|\w+)\s*\{/.exec(s.slice(i)))) {
            i += b[0].length;
            branches[b[1]] = nodes(true, plural || w === "plural");
            i++;
          }
          while (/\s/.test(s[i])) i++;
          if (s[i] !== "}" || !("other" in branches)) fail("can't read " + name, s);
          i++;
          return [w, name, branches];
        }
        if (w !== "cap" && w !== "spell") fail("can't read " + name, s);
        mods.push(w);
      }
      if (s[i] !== "}") fail("can't read " + name, s);
      i++;
      return ["arg", name, mods];
    }
    return nodes(false, false);
  }

  function pluralForm(lang, n) {
    n = Math.abs(n);
    if (lang === "fr") return n < 2 ? "one" : "other";
    return n === 1 ? "one" : "other";
  }
  function cap(s) { return s.slice(0, 1).toUpperCase() + s.slice(1); }

  // One language: its texts and its formats, as dashboard.py embeds them.
  function Language(code, data) {
    var f = data.format, cache = {};
    this.code = code;
    this.format = f;

    function write(nodes, params, n) {
      return nodes.map(function (node) {
        if (typeof node === "string") return node;
        if (node[0] === "#") return String(n);
        var name = node[1], value = params[name];
        if (!(name in params)) throw new Error("the message has no value for " + name);
        if (node[0] === "plural") {
          var form = ["=" + value, pluralForm(code, value), "other"].filter(function (b) { return b in node[2]; })[0];
          return write(node[2][form], params, value);
        }
        if (node[0] === "select") return write(node[2][String(value) in node[2] ? String(value) : "other"], params, n);
        var spelled = node[2].indexOf("spell") >= 0 && value >= 0 && value < f.count_words.length;
        var s = spelled ? f.count_words[value] : String(value);
        return node[2].indexOf("cap") >= 0 ? cap(s) : s;
      }).join("");
    }
    this.t = function (key, params) {
      if (!(key in data.messages)) throw new Error("no text " + key);
      var s = write(cache[key] || (cache[key] = parse(data.messages[key])), params || {});
      return code === "en-XA" && s ? "⟦" + s + "~".repeat(Math.round(s.length * 0.3)) + "⟧" : s;
    };
    this.has = function (key) { return key in data.messages; };
    this.join = function (items) {
      return items.length < 2 ? items.join("") :
        items.slice(0, -1).join(f.list.comma) + f.list.and + items[items.length - 1];
    };
    this.marks = function (s) { return s.replace(".", f.decimal); };
    this.percent = function (s) { return f.percent.replace("{n}", s); };
    // dashboard.money
    this.money = function (v, currency, symbols) {
      if (v === null || v === undefined || isNaN(v)) return f.na;
      var sign = v < 0 ? "−" : "", a = Math.abs(v), body = null, me = this;
      f.page_units.forEach(function (u) {
        if (body === null && a >= u[0]) {
          var x = a / u[0];
          body = u[1].replace("{n}", me.marks(x.toFixed(x < 10 ? u[2] : u[3])));
        }
      });
      if (body === null) body = a.toFixed(0);
      var sym = symbols[currency];
      if (!sym) return sign + body + (currency ? " " + currency : "");
      return sign + f.amount.replace("{c}", (f.page_symbols || {})[sym] || sym).replace("{n}", body);
    };
  }

  root.MMMText = { Language: Language, parse: parse };
  if (typeof module !== "undefined" && module.exports) module.exports = root.MMMText;
})(typeof window !== "undefined" ? window : globalThis);
