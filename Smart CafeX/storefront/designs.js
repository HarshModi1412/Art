/* =========================================================================
   Six storefront designs, each with its own page layout.

   store.js draws every shop. When the seller's theme is one of these, it asks
   the design here for the home page and for the product card instead of using
   its own. Everything else (bag, checkout, product page, orders, sign-in) is
   shared, and designs.css dresses it to match.

   Rules every design keeps:
   - each product appears once on the home page
   - every section the seller can switch on in the builder is drawn, and is
     marked with ed() so clicking it there opens the right controls
   - text the seller can edit always comes from the site, never from here
   ========================================================================= */

/* ------------------------------------------------------------ what to show */
function dzShop() {
  const all = S.products, sec = S.site.sections || {};
  const picked = all.filter((p) => p.featured);
  const spot = sec.spotlight
    ? all.find((p) => p.spotlight) || all.find((p) => p.in_stock && !p.featured && p.image_url) || all[0]
    : null;
  const others = all.length > 3 ? all.filter((p) => p !== spot) : all;
  const featured = !sec.featured ? []
    : picked.length ? picked.filter((p) => others.includes(p)).slice(0, 10)
    // nothing picked: take a few, and leave at least one full row for the grid
    : others.filter((p) => p.in_stock).slice(0, others.length < 7 ? 0 : Math.min(5, others.length - 4));
  return { all, picked, spot, featured, rest: others.filter((p) => !featured.includes(p)) };
}

/* Products under their category, in the order the shop lists its categories. */
function dzGroups(items) {
  const groups = (S.data.categories || [])
    .map((c) => ({ name: c.name, image: c.image, items: items.filter((p) => p.category === c.name) }));
  groups.push({ name: "", image: "", items: items.filter((p) => !p.category) });
  return groups.filter((g) => g.items.length);
}

/* ------------------------------------------------------------------ pieces */
const DZ_CLIP = /\.(mp4|webm|mov|m4v)$/i;

function dzPic(src, alt, now) {
  if (!src) return `<span class="dz-ph">${ic("image")}</span>`;
  if (DZ_CLIP.test(src)) return `<video src="${esc(src)}" autoplay muted loop playsinline></video>`;
  return `<img src="${esc(src)}" alt="${esc(alt || "")}" ${now ? `fetchpriority="high"` : `loading="lazy"`} />`;
}

function dzHeroPic() {
  const h = S.site.hero || {};
  if (h.video_url) {
    return `<video src="${esc(h.video_url)}" ${h.image_url ? `poster="${esc(h.image_url)}"` : ""} autoplay muted loop playsinline></video>`;
  }
  const src = h.image_url || (S.products.find((p) => p.image_url) || {}).image_url;
  return src ? dzPic(src, S.site.brand, true) : "";
}

const dzOff = (p) => (p.mrp && p.price && p.mrp > p.price ? Math.round((1 - p.price / p.mrp) * 100) : 0);

function dzPrice(p) {
  const off = dzOff(p);
  return `<div class="dz-price"><b>${priceLabel(p)}</b>${off ? `<s>${money(p.mrp)}</s><em>${off}% off</em>` : ""}</div>`;
}

function dzBuy(p, cls) {
  if (!p.in_stock) return "";
  return (p.variants || []).length
    ? `<button class="${cls}" data-open="${esc(p.id)}" aria-label="Choose options for ${esc(p.name)}">${ic("arrow-right")}<span>Choose</span></button>`
    : `<button class="${cls}" data-add="${esc(p.id)}" aria-label="Add ${esc(p.name)} to bag">${ic("plus")}<span>Add</span></button>`;
}

function dzCard(p) {
  const pic = p.image_url || (p.images || [])[0] || "";
  const few = p.in_stock && p.available != null && p.available <= 5;
  return `
  <article class="dz-card ${p.in_stock ? "" : "sold"} ${p.video_url ? "has-vid" : ""}" data-p="${esc(p.id)}">
    <div class="dz-pic">${dzPic(pic, p.name)}
      ${p.video_url ? `<video class="card-vid" muted loop playsinline preload="none" src="${esc(p.video_url)}"></video>` : ""}
      ${p.in_stock ? "" : `<span class="dz-flag">Sold out</span>`}${few ? `<span class="dz-flag few">${p.available} left</span>` : ""}
    </div>
    <div class="dz-txt">
      ${p.category ? `<span class="dz-cat">${esc(p.category)}</span>` : ""}
      <h3 class="dz-name"><a href="#product/${esc(p.id)}">${esc(p.name)}</a></h3>
      ${p.description ? `<p class="dz-desc">${esc(p.description)}</p>` : ""}
      ${dzPrice(p)}
    </div>
    ${dzBuy(p, "dz-add")}
  </article>`;
}

/* A grid that ends on a full row, or as near to one as the count allows. */
function dzGrid(list, cls) {
  const n = list.length;
  const fit = (sizes) => sizes.find((c) => n % c === 0) || (n < sizes[0] ? n : sizes.reduce((a, c) => (n % c > n % a ? c : a)));
  return `<div class="dz-grid ${cls || ""}" style="--c:${fit([4, 3, 5])};--t:${fit([3, 2])}">${list.map((p) => dzCard(p)).join("")}</div>`;
}

/* A heading, the seller's small label beside it, and a link when there is more. */
function dzHead(title, label, more) {
  return `<header class="dz-head"><h2>${esc(title)}</h2>${label ? `<p>${esc(label)}</p>` : ""}${more || ""}</header>`;
}
const dzMore = (n, cat) =>
  `<button class="dz-more" ${cat ? `data-cat="${esc(cat)}"` : `data-go="shop"`}>View all ${n}${ic("arrow-right")}</button>`;

function dzCta() {
  const story = (S.site.sections || {}).story && (S.site.story || {}).body;
  return `<div class="dz-cta"><button class="b p" data-go="shop">${esc((S.site.hero || {}).cta_text || "Shop now")}${ic("arrow-right")}</button>
    ${story ? `<a class="b g" href="#story">Our story</a>` : ""}</div>`;
}

/* ---------------------------------------------------------------- sections */
/* Each returns "" when the seller has it switched off or has nothing in it. */
const dzOn = (key) => !!(S.site.sections || {})[key];

const DZ = {
  hero(cls, inner) {
    const h = S.site.hero || {};
    return `<section class="dz-hero ${cls} ${dzHeroPic() ? "" : "bare"}" data-align="${esc(h.align || "left")}"${ed("hero", "Hero section")}>${inner}</section>`;
  },
  title: () => esc((S.site.hero || {}).heading || S.site.brand || "Welcome"),
  sub: () => `<p class="dz-sub">${esc((S.site.hero || {}).sub || "Everything we make, in one place.")}</p>`,

  featured(cls) {
    const { featured } = dzShop(), c = S.site.copy || {};
    return featured.length ? `<section class="dz-sec dz-feat"${ed("featured", "Featured rail")}><div class="wrap">
      ${dzHead(c.feat_title || "Featured", c.feat_eyebrow)}${dzGrid(featured, cls)}</div></section>` : "";
  },

  products(cls) {
    const { rest, all } = dzShop(), c = S.site.copy || {};
    return rest.length ? `<section class="dz-sec dz-all"${ed("products", "Product grid")}><div class="wrap">
      ${dzHead(c.all_title || "All products", c.all_eyebrow, all.length > 4 ? dzMore(all.length) : "")}
      ${dzGrid(rest.slice(0, 12), cls)}</div></section>` : "";
  },

  cats() {
    const cats = S.data.categories || [], c = S.site.copy || {};
    return dzOn("categories") && cats.length ? `<section class="dz-sec dz-cats"${ed("categories", "Category rail")}><div class="wrap">
      ${dzHead(c.cat_title || "Shop by category", c.cat_eyebrow)}
      <div class="dz-catlist">${cats.map((x) => `<button class="dz-catbtn" data-cat="${esc(x.name)}">
        <span class="dz-catpic">${dzPic(x.image, "")}</span><b>${esc(x.name)}</b><i>${x.count}</i></button>`).join("")}</div></div></section>` : "";
  },

  spot() {
    const p = dzShop().spot;
    if (!p) return "";
    return `<section class="dz-sec dz-spot"${ed("spotlight", "Spotlight product")}><div class="wrap">
      <div class="dz-spot-pic">${dzPic(p.video_url || p.image_url || (p.images || [])[0], p.name)}</div>
      <div class="dz-spot-txt">${p.category ? `<span class="dz-cat">${esc(p.category)}</span>` : ""}
        <h2>${esc(p.name)}</h2>${p.description ? `<p>${esc(p.description)}</p>` : ""}
        ${(p.highlights || []).length ? `<ul>${p.highlights.map((h) => `<li>${esc(h)}</li>`).join("")}</ul>` : ""}
        ${dzPrice(p)}
        <div class="dz-cta">${p.in_stock && !(p.variants || []).length ? `<button class="b p" data-add="${esc(p.id)}">Add to bag${ic("bag")}</button>` : ""}
          <button class="b ${p.in_stock && !(p.variants || []).length ? "g" : "p"}" data-p2="${esc(p.id)}">See details</button></div>
      </div></div></section>`;
  },

  promises() {
    const rows = S.site.highlights || [];
    return dzOn("highlights") && rows.length ? `<section class="dz-prom"${ed("highlights", "Promise strip")}><ul class="wrap">
      ${rows.map((h) => `<li>${ic(h.icon || "check")}<div><b>${esc(h.title)}</b><span>${esc(h.text)}</span></div></li>`).join("")}</ul></section>` : "";
  },

  story() {
    const s = S.site.story || {}, c = S.site.copy || {};
    return dzOn("story") && s.body ? `<section class="dz-sec dz-story ${s.image_url ? "" : "no-pic"}" id="story"${ed("story", "Our story")}><div class="wrap">
      ${s.image_url ? `<div class="dz-story-pic">${dzPic(s.image_url, s.title)}</div>` : ""}
      <div class="dz-story-txt">${dzHead(s.title || "Our story", c.story_eyebrow)}<p>${esc(s.body)}</p></div></div></section>` : "";
  },

  gallery() {
    const g = S.site.gallery || [], c = S.site.copy || {};
    return dzOn("gallery") && g.length ? `<section class="dz-sec dz-look"${ed("gallery", "Lookbook")}><div class="wrap">
      ${dzHead(c.gallery_title || "In the wild", c.gallery_eyebrow)}</div>
      <div class="dz-film" tabindex="0" aria-label="${esc(c.gallery_title || "Photos")}">${g.map((x) => `<figure>${dzPic(x.url, x.caption)}${x.caption ? `<figcaption>${esc(x.caption)}</figcaption>` : ""}</figure>`).join("")}</div></section>` : "";
  },

  manifesto() {
    return dzOn("manifesto") && S.site.manifesto
      ? `<section class="dz-sec dz-say"${ed("manifesto", "Statement")}><div class="wrap"><p>${esc(S.site.manifesto)}</p></div></section>` : "";
  },

  reviews() {
    const t = S.site.testimonials || [], c = S.site.copy || {};
    return dzOn("testimonials") && t.length ? `<section class="dz-sec dz-rev"${ed("testimonials", "Customer reviews")}><div class="wrap">
      ${dzHead(c.rev_title || "What buyers say", c.rev_eyebrow)}
      <div class="dz-quotes">${t.map((r) => `<blockquote>${stars(r.rating || 5)}<p>${esc(r.text)}</p><cite>${esc(r.name || "Verified buyer")}</cite></blockquote>`).join("")}</div></div></section>` : "";
  },

  stats() {
    const rows = (S.site.stats || []).filter((x) => x.value && x.label), c = S.site.copy || {};
    return dzOn("stats") && rows.length ? `<section class="dz-sec dz-stats"${ed("stats", "Numbers")}><div class="wrap">
      <h2 class="dz-stats-h">${esc(c.stats_eyebrow || "By the numbers")}</h2>
      <dl>${rows.map((x) => `<div><dt>${esc(x.label)}</dt><dd data-count="${esc(x.value)}">${esc(x.value)}</dd></div>`).join("")}</dl></div></section>` : "";
  },

  drop() {
    const d = S.data.scarce, c = S.site.copy || {};
    return dzOn("drop") && d ? `<section class="dz-sec dz-drop"${ed("drop", "Scarcity block")}><div class="wrap">
      ${dzHead(c.drop_title || "When it's gone, it's gone", c.drop_eyebrow)}
      <p><b>${d.left}</b><span>${d.left === 1 ? "piece" : "pieces"} left of ${esc(d.name)}</span></p>
      <button class="b p" data-p2="${esc(d.id)}">See it${ic("arrow-right")}</button></div></section>` : "";
  },

  news() {
    const c = S.site.copy || {};
    return dzOn("newsletter") ? `<section class="dz-sec dz-news"${ed("newsletter", "Newsletter")}><div class="wrap">
      ${dzHead(c.news_title || "Stay in the loop", c.news_sub || "New drops and offers. No spam, ever.")}
      <form id="newsForm"><input type="email" placeholder="you@email.com" aria-label="Your email" required /><button class="b p">${esc(c.news_cta || "Join")}</button></form></div></section>` : "";
  },
};

/* ------------------------------------------------------------- the designs */
const DESIGNS = {
  /* Clothing. The photograph is the page; the headline is as wide as the screen. */
  runway: {
    home() {
      const h = S.site.hero || {}, pic = dzHeroPic(), title = h.heading || S.site.brand || "Welcome";
      const longest = Math.max(...title.split(/\s+/).map((w) => w.length));
      return DZ.hero(pic ? "pic" : "", `${pic}<div class="dz-veil" style="opacity:${(h.overlay == null ? 45 : h.overlay) / 60}"></div>
          <div class="wrap"><h1 style="--len:${title.length};--word:${longest}">${esc(title)}</h1><div class="dz-hero-foot">${DZ.sub()}${dzCta()}</div></div>`)
        + DZ.featured("mosaic") + DZ.cats() + DZ.spot() + DZ.products() + DZ.manifesto() + DZ.gallery()
        + DZ.story() + DZ.reviews() + DZ.stats() + DZ.drop() + DZ.news() + DZ.promises();
    },
  },

  /* Jewellery. Three palace windows, the middle one yours, a piece in each side. */
  jharokha: {
    home() {
      const pic = dzHeroPic(), rest = S.products.filter((p) => p.image_url && !pic.includes(esc(p.image_url)));
      const sides = rest.length > 1 ? rest.slice(-2) : [];
      const side = (p) => (p ? `<button class="dz-arch side" data-p2="${esc(p.id)}" aria-label="${esc(p.name)}">${dzPic(p.image_url, p.name)}</button>` : "");
      return DZ.hero("", `<div class="wrap"><div class="dz-hero-txt"><h1>${DZ.title()}</h1>${DZ.sub()}${dzCta()}</div>
          <div class="dz-arches">${side(sides[0])}<div class="dz-arch">${pic}</div>${side(sides[1])}</div></div>`)
        + DZ.featured() + DZ.spot() + DZ.cats() + DZ.products() + DZ.manifesto() + DZ.story()
        + DZ.reviews() + DZ.gallery() + DZ.promises() + DZ.stats() + DZ.drop() + DZ.news();
    },
  },

  /* Perfume and beauty. One ruled sheet, like the label on the bottle. */
  label: {
    home() {
      return `<div class="dz-sheet">` + DZ.hero("", `<div class="dz-hero-txt"><h1>${DZ.title()}</h1>${DZ.sub()}${dzCta()}</div>
          <div class="dz-hero-pic">${dzHeroPic()}</div>`)
        + DZ.promises() + DZ.featured() + DZ.spot() + DZ.products() + DZ.cats() + DZ.story() + DZ.stats()
        + DZ.manifesto() + DZ.reviews() + DZ.gallery() + DZ.drop() + DZ.news() + `</div>`;
    },
  },

  /* Ethnic wear, gifts, snacks. Matchbox labels and painted trucks. */
  bazaar: {
    home() {
      const prices = S.products.filter((p) => p.in_stock && p.price != null).map((p) => p.price);
      const burst = prices.length ? `<div class="dz-burst"><span>from</span><b>${money(Math.min(...prices))}</b></div>` : "";
      return DZ.hero("", `<div class="wrap"><div class="dz-hero-txt"><h1>${DZ.title()}</h1>${DZ.sub()}${dzCta()}</div>
          <div class="dz-hero-pic"><div>${dzHeroPic()}</div>${burst}</div></div>`)
        + DZ.promises() + DZ.cats() + DZ.featured() + DZ.spot() + DZ.products() + DZ.manifesto()
        + DZ.reviews() + DZ.story() + DZ.gallery() + DZ.stats() + DZ.drop() + DZ.news();
    },
  },

  /* Food and everyday things. The home page is the shop. */
  daily: {
    bagBar: true,        // on phones the bag follows you while you shop
    home() {
      const { all, picked, spot } = dzShop(), c = S.site.copy || {};
      const groups = dzGroups(all.filter((p) => p !== spot && !(dzOn("featured") && picked.includes(p))));
      const shown = groups.reduce((n, g) => n + g.items.length, 0);   // a small range fits one row of shelves
      return DZ.hero("", `<div class="wrap"><div class="dz-banner"><div class="dz-hero-txt"><h1>${DZ.title()}</h1>${DZ.sub()}${dzCta()}</div>
          <div class="dz-hero-pic">${dzHeroPic()}</div></div></div>`)
        + DZ.cats() + (picked.length ? DZ.featured() : "")
        + `<div class="wrap dz-shelves" style="--row:${shown <= 7 ? Math.max(shown, 4) : 6}"${ed("products", "Product grid")}>${groups.map((g) => `<section class="dz-shelf" style="--n:${Math.min(g.items.length, 6)};--m:${Math.min(g.items.length, 4)}">
            ${dzHead(g.name || c.all_title || "All products", "", g.items.length > 12 ? dzMore(g.items.length, g.name) : "")}
            ${dzGrid(g.items.slice(0, 12))}</section>`).join("")}</div>`
        + DZ.spot() + DZ.promises() + DZ.reviews() + DZ.drop() + DZ.story() + DZ.gallery() + DZ.manifesto() + DZ.stats() + DZ.news();
    },
  },

  /* Home and handmade. A chapter for every category: one piece large, which
     stays in place while the others scroll past beside it. */
  rooms: {
    home() {
      const { all, picked, spot } = dzShop(), c = S.site.copy || {};
      const groups = dzGroups(all.filter((p) => p !== spot && !(dzOn("featured") && picked.includes(p))));
      const cats = S.data.categories || [];
      const list = dzOn("categories") && cats.length ? `<nav class="dz-rooms-nav" aria-label="${esc(c.cat_title || "Categories")}"${ed("categories", "Category rail")}><div class="wrap">
          <span>${esc(c.cat_title || "Shop by category")}</span>${cats.map((x) => `<a href="#" data-cat="${esc(x.name)}">${esc(x.name)} <i>${x.count}</i></a>`).join("")}</div></nav>` : "";
      return DZ.hero("", `<div class="wrap"><div class="dz-hero-pic">${dzHeroPic()}</div>
          <div class="dz-hero-txt"><h1>${DZ.title()}</h1><div>${DZ.sub()}${dzCta()}</div></div></div>`)
        + list + (picked.length ? DZ.featured() : "")
        + `<div class="dz-chapters"${ed("products", "Product grid")}>${groups.map((g) => {
          const lead = g.items.find((p) => p.in_stock && p.image_url) || g.items[0], more = g.items.filter((p) => p !== lead);
          return `<section class="dz-chapter ${more.length ? "" : "alone"}"><div class="wrap">
            <div class="dz-lead"><h2>${esc(g.name || c.all_title || "All products")}</h2>${dzCard(lead)}</div>
            ${more.length ? `<div>${dzGrid(more.slice(0, 6))}${more.length > 6 ? dzMore(g.items.length, g.name) : ""}</div>` : ""}</div></section>`;
        }).join("")}</div>`
        + DZ.spot() + DZ.story() + DZ.gallery() + DZ.reviews() + DZ.manifesto() + DZ.promises() + DZ.stats() + DZ.drop() + DZ.news();
    },
  },
};
