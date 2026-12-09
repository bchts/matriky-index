// Stažení skenů v prohlížeči, kde archiv pouští obrázky jen do stránky s ověřenou relací (Acta Publica MZA,
// eBadatelna SOA Praha). Vkládá se do karty, ve které uživatel knihu otevřel a prošel ověřením; ověření se nikdy
// neobchází. Snímky se ukládají přes stažení prohlížeče jako <předpona>_<snímek>.jpg (Chrome se napoprvé zeptá, zda
// smí stránka stahovat více souborů). Stav běhu je ve window.__stah.
//
//   mzaSeznam()                                   [{snimek, dzi}] všech snímků knihy z prohlížeče MZA
//   await mzaObrazek(dzi, 2400)                   Blob JPEG snímku složený z dlaždic Deep Zoom
//   stahniMza(seznam, {predpona, sirka, prodleva}) stáhne snímky na pozadí (prodleva mezi snímky, výchozí 2 s)
//   stahniEbadatelna(matrikaId, od, do, {predpona, prodleva})  snímky z prohlížeče eBadatelny, výchozí 15 s
//
// Acta Publica dává jen dlaždice Deep Zoom (asi 150 na snímek v šířce 2400 px) a po desítkách rychlých dotazů
// přestane odpovídat; mzaObrazek proto čeká prodlevaDlazdice mezi dlaždicemi a při chybě sítě skončí.

function mzaSeznam() {
  const h = document.documentElement.outerHTML;
  return (h.match(/"[^"]*Deepzoom=[^"]*\.dzi"/g) || []).map((s, i) => ({ snimek: i + 1, dzi: JSON.parse(s) }));
}

async function mzaObrazek(dzi, sirka = 2400, prodlevaDlazdice = 300) {
  const r = await fetch(dzi);
  if (!r.ok) throw new Error(`dzi ${r.status}`);
  const x = new DOMParser().parseFromString(await r.text(), "application/xml");
  const im = x.getElementsByTagName("Image")[0], sz = x.getElementsByTagName("Size")[0];
  const dlazdice = +im.getAttribute("TileSize"), presah = +im.getAttribute("Overlap"), fmt = im.getAttribute("Format");
  const W = +sz.getAttribute("Width"), H = +sz.getAttribute("Height");
  const maxUroven = Math.ceil(Math.log2(Math.max(W, H)));
  let uroven = maxUroven;
  while (uroven > 0 && Math.ceil(W / 2 ** (maxUroven - uroven + 1)) >= sirka) uroven--;
  const w = Math.ceil(W / 2 ** (maxUroven - uroven)), h = Math.ceil(H / 2 ** (maxUroven - uroven));
  const platno = new OffscreenCanvas(w, h), ctx = platno.getContext("2d");
  const zaklad = dzi.replace(/\.dzi$/, "_files/");
  for (let row = 0; row * dlazdice < h; row++) {
    for (let col = 0; col * dlazdice < w; col++) {
      const t = await fetch(`${zaklad}${uroven}/${col}_${row}.${fmt}`);
      if (!t.ok) throw new Error(`dlaždice ${uroven}/${col}_${row}: ${t.status}`);
      const bmp = await createImageBitmap(await t.blob());
      ctx.drawImage(bmp, col * dlazdice - (col ? presah : 0), row * dlazdice - (row ? presah : 0));
      await cekej(prodlevaDlazdice);
    }
  }
  return await platno.convertToBlob({ type: "image/jpeg", quality: 0.88 });
}

function ulozit(blob, jmeno) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = jmeno;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 5000);
}

const cekej = ms => new Promise(r => setTimeout(r, ms));

function stahniMza(seznam, { predpona = "mza", sirka = 2400, prodleva = 2000 } = {}) {
  window.__stah = { celkem: seznam.length, hotovo: 0, chyby: [], bezi: true };
  (async () => {
    for (const s of seznam) {
      if (!window.__stah.bezi) break;
      try {
        ulozit(await mzaObrazek(s.dzi, sirka), `${predpona}_${String(s.snimek).padStart(4, "0")}.jpg`);
        window.__stah.hotovo++;
      } catch (e) {
        window.__stah.chyby.push([s.snimek, String(e)]);
        if (/ 403| 429| 503/.test(String(e))) break; // archiv odmítá: přestat
      }
      await cekej(prodleva);
    }
    window.__stah.bezi = false;
  })();
  return window.__stah;
}

// eBadatelna připravuje obrázek snímku až pro zobrazenou stránku prohlížeče (adresa ?N--scanImage platí jen pro ni),
// proto se každý snímek otevře ve skrytém rámu a uloží se obrázek, který rám zobrazil.
async function ebObrazek(matrikaId, k, limit = 60000) {
  const ram = document.createElement("iframe");
  ram.style.cssText = "position:absolute;left:-10000px;width:1200px;height:900px";
  ram.src = `/d/${matrikaId}/${k}`;
  document.body.appendChild(ram);
  try {
    const t0 = Date.now();
    for (;;) {
      await cekej(500);
      const img = ram.contentDocument && ram.contentDocument.querySelector("#scanImage");
      if (img && img.complete && img.naturalWidth > 1000) {
        const c = new OffscreenCanvas(img.naturalWidth, img.naturalHeight);
        c.getContext("2d").drawImage(img, 0, 0);
        return await c.convertToBlob({ type: "image/jpeg", quality: 0.9 });
      }
      if (Date.now() - t0 > limit) throw new Error("snímek se nenačetl (ověření robotů nebo odmítnutí?)");
    }
  } finally {
    ram.remove();
  }
}

function stahniEbadatelna(matrikaId, od, doSnimku, { predpona = `soapraha-${matrikaId}`, prodleva = 15000 } = {}) {
  window.__stah = { celkem: doSnimku - od + 1, hotovo: 0, chyby: [], bezi: true };
  (async () => {
    for (let k = od; k <= doSnimku; k++) {
      if (!window.__stah.bezi) break;
      const t0 = Date.now();
      try {
        ulozit(await ebObrazek(matrikaId, k), `${predpona}_${String(k).padStart(4, "0")}.jpg`);
        window.__stah.hotovo++;
      } catch (e) {
        window.__stah.chyby.push([k, String(e)]);
        break; // u eBadatelny po první chybě přestat
      }
      await cekej(Math.max(0, prodleva - (Date.now() - t0)));
    }
    window.__stah.bezi = false;
  })();
  return window.__stah;
}

Object.assign(globalThis, { mzaSeznam, mzaObrazek, ulozit, cekej, stahniMza, ebObrazek, stahniEbadatelna });
