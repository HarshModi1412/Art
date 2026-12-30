/* Free lapsed buyer finder. Runs only in the visitor's browser: the orders are
   read from the text box and never sent anywhere. A port of free_tools.py's
   parse_orders, lapsed_buyers and wa_number and of campaign_writer.message_for
   for a win-back note with no offer, no link and no code; scripts/test_free_tools.py
   checks that both give the same answer on the same orders. */
(function () {
  "use strict";
  var V = window.OTM_VOICES, CTA = window.OTM_CTA, MAXL = 500, MAXC = 60000;
  var MONTHS = {jan:1,feb:2,mar:3,apr:4,may:5,jun:6,jul:7,aug:8,sep:9,oct:10,nov:11,dec:12,
    january:1,february:2,march:3,april:4,june:6,july:7,august:8,september:9,october:10,
    november:11,december:12};
  var HEADER = ["name","customer","phone","mobile","date","order date","product","item"];

  function digits(s) { return String(s).replace(/\D/g, ""); }
  function mk(y, m, d) {
    if (m < 1 || m > 12 || d < 1) return null;
    var dt = new Date(Date.UTC(y, m - 1, d));
    return dt.getUTCDate() === d && dt.getUTCMonth() === m - 1 ? dt : null;
  }
  function yy(y) { y = +y; return y < 69 ? 2000 + y : 1900 + y; }
  function asDate(tok) {
    var t = String(tok).trim().replace(/,/g, "");
    if (!/\d/.test(t) || digits(t).length >= 9) return null;
    var m;
    if ((m = /^(\d{1,2})[\/\-.](\d{1,2})[\/\-.](\d{4})$/.exec(t))) return mk(+m[3], +m[2], +m[1]);
    if ((m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(t))) return mk(+m[1], +m[2], +m[3]);
    if ((m = /^(\d{1,2})[\/\-](\d{1,2})[\/\-](\d{2})$/.exec(t))) return mk(yy(m[3]), +m[2], +m[1]);
    if ((m = /^(\d{1,2}) ([A-Za-z]+) (\d{4}|\d{2})$/.exec(t))) {
      var mo = MONTHS[m[2].toLowerCase()];
      if (!mo || (m[3].length === 2 && m[2].length > 3)) return null;
      return mk(m[3].length === 2 ? yy(m[3]) : +m[3], mo, +m[1]);
    }
    if ((m = /^([A-Za-z]+) (\d{1,2}) (\d{4})$/.exec(t))) {
      var mo2 = MONTHS[m[1].toLowerCase()];
      return mo2 ? mk(+m[3], mo2, +m[2]) : null;
    }
    return null;
  }
  function lines(text) {
    var raw = String(text || ""), cut = raw.length > MAXC;
    var out = raw.slice(0, MAXC).split(/\r?\n|\r/).map(function (l) { return l.trim(); })
      .filter(function (l) { return l; });
    if (out.length > MAXL) { out = out.slice(0, MAXL); cut = true; }
    return {lines: out, cut: cut};
  }
  function parseOrders(rows) {
    var orders = [], skipped = 0;
    rows.forEach(function (ln, i) {
      var parts = (ln.indexOf("\t") >= 0 ? ln.split("\t") : ln.split(","))
        .map(function (p) { return p.trim(); }).filter(function (p) { return p; });
      if (i === 0 && parts.length && parts.every(function (p) { return HEADER.indexOf(p.toLowerCase()) >= 0; })) return;
      var phone = "", when = null, rest = [];
      parts.forEach(function (p) {
        var d = digits(p);
        if (!phone && d.length >= 10 && d.length <= 13 && d.length >= p.replace(/ /g, "").length - 2) phone = d;
        else if (when === null && asDate(p)) when = asDate(p);
        else rest.push(p);
      });
      var name = rest.length ? rest[0] : "", product = rest.slice(1).join(", ");
      if (when === null || !(name || phone)) { skipped++; return; }
      orders.push({name: name, phone: phone, date: when, product: product});
    });
    return {orders: orders, skipped: skipped};
  }
  function waNumber(d, inr) {
    if (d.length === 10) return inr ? "91" + d : "";
    if (d.length === 11 && d[0] === "0" && inr) return "91" + d.slice(1);
    return d.length >= 11 && d.length <= 13 ? d : "";
  }
  function firstName(full) {
    var s = String(full || "").trim();
    if (!s || /^(cust|customer|c)?[\s#_-]*\d+$/i.test(s)) return "";
    var f = s.split(/\s+/)[0].replace(/^[,.]+|[,.]+$/g, "");
    return f.length >= 2 ? f : "";
  }
  function cleanProduct(name) {
    var s = String(name || "").trim();
    if (!s || ["-", "\u2014", "nan", "none", "null"].indexOf(s.toLowerCase()) >= 0) return "";
    if (s.indexOf(" ") < 0 && /^[A-Za-z0-9_.\/#-]{3,24}$/.test(s) && /\d/.test(s)) return "";
    var seps = [" | ", " \u2013 ", " \u2014 ", " - ", ", ", " / ", " ("];
    for (var i = 0; i < seps.length; i++) {
      if (s.indexOf(seps[i]) >= 0) {
        var head = s.split(seps[i])[0].trim();
        if (head.length >= 3) { s = head; break; }
      }
    }
    return s.slice(0, 60).trim();
  }
  function fill(t, v) {
    return String(t || "").replace(/\{(name|product|pick|offer|code|expiry|link|brand|occasion|orders|chatlink)\}/g,
      function (_, k) { return v[k] || ""; });
  }
  function message(b, i, brand) {
    var v = V[i % V.length];
    var vals = {name: firstName(b.name) || "there", product: b.product, brand: brand, orders: String(b.orders)};
    var first = [fill(v.open, vals)];
    if (b.product) {
      var loyal = b.orders >= 3 ? (v.loyal || "") : "";
      if (loyal && loyal.indexOf("{product}") >= 0) first.push(fill(loyal, vals));
      else {
        if (v.bought) first.push(fill(v.bought, vals));
        if (loyal) first.push(fill(loyal, vals));
      }
    }
    var parts = ["_A personal note from the founder of " + brand + "_",
      first.filter(function (p) { return p.trim(); }).join(" "),
      fill(v.none, vals), fill(CTA[i % 3], vals), fill(v.close, vals) + "\nFounder, " + brand];
    return parts.filter(function (p) { return p.trim(); }).join("\n\n").trim().slice(0, 1000);
  }
  function lapsed(rows, days, shop, inr, today) {
    var p = parseOrders(rows), by = {}, keys = [];
    p.orders.forEach(function (o) {
      var k = o.phone || o.name.toLowerCase();
      if (!by[k]) { by[k] = []; keys.push(k); }
      by[k].push(o);
    });
    var buyers = keys.map(function (k) {
      var os = by[k], last = os[0].date, names = [], counts = {}, order = [];
      os.forEach(function (o) {
        if (o.date > last) last = o.date;
        if (o.name) names.push(o.name);
        if (o.product) { if (!(o.product in counts)) { counts[o.product] = 0; order.push(o.product); } counts[o.product]++; }
      });
      var top = "";
      order.forEach(function (x) { if (!top || counts[x] > counts[top]) top = x; });
      return {name: names.length ? names[names.length - 1] : "", phone: os[0].phone, orders: os.length,
        last: last, since: Math.round((today - last) / 864e5), product: cleanProduct(top)};
    });
    var out = buyers.filter(function (b) { return b.since >= days; });
    out.sort(function (a, b) { return (b.orders - a.orders) || (a.since - b.since); });
    var brand = String(shop || "").trim().slice(0, 60) || "our shop";
    out.forEach(function (b, i) {
      b.message = message(b, i, brand);
      var n = waNumber(b.phone, inr);
      b.wa = n ? "https://wa.me/" + n + "?text=" + encodeURIComponent(b.message) : "";
    });
    return {orders: p.orders.length, skipped: p.skipped, buyers: buyers.length, lapsed: out,
      repeat: out.filter(function (b) { return b.orders >= 2; }).length, days: days, today: today};
  }
  window.OTM_LAPSED = {lapsed: lapsed, lines: lines};

  var form = document.getElementById("lapsed-form");
  if (!form) return;
  var box = document.getElementById("results");
  function el(tag, text, cls) { var e = document.createElement(tag); if (text) e.textContent = text; if (cls) e.className = cls; return e; }
  function waHtml(p, text) {
    text.split("\n").forEach(function (line, i) {
      if (i) p.appendChild(document.createElement("br"));
      var m = /^_(.+)_$/.exec(line);
      if (m) p.appendChild(el("i", m[1])); else p.appendChild(document.createTextNode(line));
    });
  }
  form.addEventListener("submit", function (ev) {
    ev.preventDefault();
    box.textContent = "";
    var L = lines(form.orders.value), days = parseInt(form.days.value, 10) || 60;
    var now = new Date(), today = new Date(Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()));
    var res = document.createElement("div"); res.className = "result";
    box.appendChild(res);
    if (!L.lines.length) { res.appendChild(el("p", "Paste at least one order, one per line.")); return; }
    var r = lapsed(L.lines, days, form.shop.value, form.dataset.inr === "1", today);
    var notes = [];
    if (L.cut) notes.push("Only the first " + MAXL + " lines were read.");
    if (r.skipped) notes.push(r.skipped + (r.skipped === 1 ? " line had no date or no name and phone, so it was left out."
                                                          : " lines had no date or no name and phone, so they were left out."));
    var note = notes.length ? " " + notes.join(" ") : "";
    if (!r.orders) { res.appendChild(el("p", "No order could be read. Each line needs a name or phone and an order date, like: Zoya, 9876543210, 12/08/2026, Jhumkas." + note)); return; }
    if (!r.lapsed.length) { res.appendChild(el("p", "All " + r.buyers + " buyers ordered in the last " + days + " days." + note)); return; }
    var lead = r.lapsed.length + " of your " + r.buyers + " buyers have not ordered in " + days + " days or more.";
    if (r.repeat) lead += " " + r.repeat + " of them ordered more than once, so they are listed first: they are the easiest to bring back.";
    var p1 = el("p"); p1.appendChild(el("b", lead)); if (note) p1.appendChild(document.createTextNode(note)); res.appendChild(p1);
    res.appendChild(el("p", "Counted to " + today.toLocaleDateString("en-GB", {day: "2-digit", month: "short", year: "numeric", timeZone: "UTC"}) + ". Worked out on this device; nothing was sent."));
    var ol = el("ol", "", "buyers");
    r.lapsed.slice(0, 100).forEach(function (b) {
      var li = document.createElement("li");
      li.appendChild(el("b", b.name || b.phone));
      var bought = b.product ? (b.orders > 1 ? ", mostly " + b.product : ", " + b.product) : "";
      li.appendChild(document.createTextNode(": " + b.orders + " order" + (b.orders !== 1 ? "s" : "") + bought + ", last one " + b.since + " days ago. "));
      if (b.wa) { var a = el("a", "Open in WhatsApp"); a.href = b.wa; a.rel = "nofollow noopener"; a.target = "_blank"; li.appendChild(a); }
      var det = document.createElement("details"), sum = el("summary", "Message"), tpl = el("div", "", "tpl"), p = document.createElement("p");
      waHtml(p, b.message); tpl.appendChild(p); det.appendChild(sum); det.appendChild(tpl); li.appendChild(det);
      ol.appendChild(li);
    });
    box.appendChild(ol);
    if (r.lapsed.length > 100) box.appendChild(el("p", "Showing the first 100 of " + r.lapsed.length + "."));
    box.scrollIntoView({behavior: "smooth", block: "start"});
  });
})();
