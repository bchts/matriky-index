// Prostředník mezi formulářem cesty 3 na webu indexu (cist.html) a GitHubem. Čtenář z webu nemá účet na GitHubu:
// formulář pošle žádost o knihu nebo hotový přepis sem, prostředník ověří, že odesílá člověk (Cloudflare Turnstile),
// zkontroluje tvar dat a jako GitHub App vloží issue „Čtu: <archiv>/<kniha>“ nebo komentář s přepisem. Kontrolu
// přepisu a zápis do indexu dělá dál workflow cteni-prepis.yml. Volitelný e-mail čtenáře zůstane jen tady (KV) a po
// oznámení z workflow (POST /oznam) se smaže. Nastavení a nasazení: README.md v této složce.
//
// Proměnné (vars): GITHUB_REPO, POVOLENY_PUVOD, GH_APP_ID, GH_INSTALLATION_ID, PRIPRAV_ARCHIVY, PRIPRAV_ZA_DEN,
// ZADOSTI_ZA_DEN, ODESILATEL, WEB. Tajemství (secrets): GH_APP_KEY, TURNSTILE_SECRET, OZNAM_TAJEMSTVI a volitelně
// RESEND_API_KEY nebo BREVO_API_KEY. KV: EMAILY.

const KNIHA = /^(portafontium|vca)\/[a-z0-9][a-z0-9-]{0,63}$/;
const RUKA = /^[A-Za-z0-9_-]{1,24}$/;
const MAX_PREPIS = 200 * 1024;
const ZNACKA_PREPISU = "<!-- cteni-prepis-web -->";
const DNI = 24 * 3600;

export default {
  async fetch(request, env) {
    const puvod = env.POVOLENY_PUVOD || "https://pe-pan.github.io";
    const cors = {
      "Access-Control-Allow-Origin": puvod,
      "Access-Control-Allow-Methods": "POST, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type",
      "Vary": "Origin",
    };
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
    const cesta = new URL(request.url).pathname;
    try {
      if (request.method !== "POST") throw new Chyba(405, "jen POST");
      if (cesta === "/oznam") return odpoved(await oznam(request, env), 200, {});
      if (request.headers.get("Origin") !== puvod) throw new Chyba(403, "formulář je jen na webu indexu");
      const data = await jsonTelo(request, 400 * 1024);
      await overTurnstile(env, data.turnstile, request.headers.get("CF-Connecting-IP"));
      if (cesta === "/zadost") return odpoved(await zadost(data, env), 200, cors);
      if (cesta === "/prepis") return odpoved(await prepis(data, env), 200, cors);
      throw new Chyba(404, "neznámá adresa");
    } catch (e) {
      const kod = e instanceof Chyba ? e.kod : 500;
      if (!(e instanceof Chyba)) console.error(e);
      return odpoved({ ok: false, chyba: e instanceof Chyba ? e.message : "chyba prostředníka, zkuste to později" },
        kod, cesta === "/oznam" ? {} : cors);
    }
  },
};

export class Chyba extends Error {
  constructor(kod, zprava) { super(zprava); this.kod = kod; }
}

function odpoved(data, kod, hlavicky) {
  return new Response(JSON.stringify(data), {
    status: kod, headers: { "Content-Type": "application/json; charset=utf-8", ...hlavicky },
  });
}

async function jsonTelo(request, max) {
  const text = await request.text();
  if (text.length > max) throw new Chyba(413, "příliš velká data");
  try { return JSON.parse(text); } catch { throw new Chyba(400, "data nejsou JSON"); }
}

async function overTurnstile(env, token, ip) {
  if (!env.TURNSTILE_SECRET) throw new Chyba(503, "odesílání ještě není zapnuté");
  if (typeof token !== "string" || !token) throw new Chyba(400, "chybí ověření, že nejste robot");
  const telo = new URLSearchParams({ secret: env.TURNSTILE_SECRET, response: token });
  if (ip) telo.set("remoteip", ip);
  const r = await fetch("https://challenges.cloudflare.com/turnstile/v0/siteverify", { method: "POST", body: telo });
  const v = await r.json();
  if (!v.success) throw new Chyba(403, "ověření, že nejste robot, neprošlo; načtěte stránku znovu");
}

// Jméno do indexu: písmena, mezery, tečka, apostrof a spojovník; jinak nic.
export function jmeno(text) {
  const t = String(text || "").normalize("NFC").replace(/[^\p{L} .'’-]/gu, " ").replace(/\s+/g, " ").trim().slice(0, 60);
  return (t.match(/\p{L}/gu) || []).length >= 2 ? t : "";
}

function email(data) {
  const e = String(data.email || "").trim();
  if (!e) return "";
  if (!data.souhlas) throw new Chyba(400, "k e-mailu chybí souhlas");
  if (e.length > 200 || !/^[^\s@<>"]+@[^\s@<>"]+\.[^\s@<>"]+$/.test(e)) throw new Chyba(400, "e-mail nemá správný tvar");
  return e;
}

// --- GitHub jako GitHub App -----------------------------------------------------------------------------------------

let tokenCache = null;

function base64url(bytes) {
  let s = "";
  for (const b of new Uint8Array(bytes)) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function derDelka(n) {
  if (n < 0x80) return [n];
  const b = [];
  while (n > 0) { b.unshift(n & 0xff); n >>= 8; }
  return [0x80 | b.length, ...b];
}

// GitHub dává klíč aplikace jako PKCS#1 („BEGIN RSA PRIVATE KEY“), WebCrypto bere jen PKCS#8: obalí se.
export function pkcs8(pem) {
  const der = Uint8Array.from(atob(pem.replace(/-----[^-]+-----/g, "").replace(/\s+/g, "")), c => c.charCodeAt(0));
  if (pem.includes("BEGIN PRIVATE KEY")) return der;
  // PrivateKeyInfo: verze 0, algoritmus rsaEncryption s NULL, klíč PKCS#1 jako OCTET STRING
  const alg = [0x30, 0x0d, 0x06, 0x09, 0x2a, 0x86, 0x48, 0x86, 0xf7, 0x0d, 0x01, 0x01, 0x01, 0x05, 0x00];
  const vnitrek = [0x02, 0x01, 0x00, ...alg, 0x04, ...derDelka(der.length)];
  const hlava = [0x30, ...derDelka(vnitrek.length + der.length), ...vnitrek];
  const out = new Uint8Array(hlava.length + der.length);
  out.set(hlava, 0);
  out.set(der, hlava.length);
  return out;
}

export async function jwt(env, ted = Math.floor(Date.now() / 1000)) {
  const klic = await crypto.subtle.importKey("pkcs8", pkcs8(env.GH_APP_KEY), { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" },
    false, ["sign"]);
  const enc = o => base64url(new TextEncoder().encode(JSON.stringify(o)));
  const vstup = `${enc({ alg: "RS256", typ: "JWT" })}.${enc({ iat: ted - 60, exp: ted + 540, iss: String(env.GH_APP_ID) })}`;
  const podpis = await crypto.subtle.sign("RSASSA-PKCS1-v1_5", klic, new TextEncoder().encode(vstup));
  return `${vstup}.${base64url(podpis)}`;
}

async function token(env) {
  if (tokenCache && tokenCache.do > Date.now() + 300e3) return tokenCache.token;
  const r = await fetch(`https://api.github.com/app/installations/${env.GH_INSTALLATION_ID}/access_tokens`, {
    method: "POST",
    headers: { Authorization: `Bearer ${await jwt(env)}`, Accept: "application/vnd.github+json", "User-Agent": "matriky-prepis" },
  });
  if (!r.ok) throw new Error(`token aplikace: ${r.status}`);
  const d = await r.json();
  tokenCache = { token: d.token, do: Date.parse(d.expires_at) };
  return d.token;
}

async function gh(env, cesta, volby = {}) {
  const r = await fetch(`https://api.github.com/${cesta}`, {
    ...volby,
    headers: {
      Authorization: `Bearer ${await token(env)}`, Accept: "application/vnd.github+json", "User-Agent": "matriky-prepis",
      ...(volby.body ? { "Content-Type": "application/json" } : {}),
    },
  });
  if (r.status === 404) return null;
  if (!r.ok) throw new Error(`GitHub ${cesta}: ${r.status}`);
  return r.json();
}

async function otevreneIssue(env, kniha) {
  for (let strana = 1; strana <= 5; strana++) {
    const seznam = await gh(env, `repos/${env.GITHUB_REPO}/issues?labels=${encodeURIComponent("čtu")}&state=open&per_page=100&page=${strana}`);
    const nalez = (seznam || []).find(i => !i.pull_request && titulKnihy(i.title) === kniha);
    if (nalez || !seznam || seznam.length < 100) return nalez || null;
  }
  return null;
}

function titulKnihy(titul) {
  const m = String(titul || "").match(/(?:^|\s)((?:portafontium|vca)\/[a-z0-9][a-z0-9-]{0,63})(?=\s|$)/);
  return m ? m[1] : null;
}

// --- žádost o knihu (krok 1) ----------------------------------------------------------------------------------------

async function pocitadlo(env, nazev, limit) {
  const klic = `${nazev}:${new Date().toISOString().slice(0, 10)}`;
  const n = Number(await env.EMAILY.get(klic)) || 0;
  if (n >= limit) return false;
  await env.EMAILY.put(klic, String(n + 1), { expirationTtl: 3 * DNI });
  return true;
}

async function zadost(data, env) {
  const kniha = String(data.kniha || "");
  if (!KNIHA.test(kniha)) throw new Chyba(400, "neznámá kniha");
  const adresa = email(data);
  const kdo = jmeno(data.jmeno);
  let issue = await otevreneIssue(env, kniha);
  let stav;
  if (issue) {
    stav = "uz-cte";
  } else {
    if (!(await gh(env, `repos/${env.GITHUB_REPO}/contents/knihy/${kniha}/kniha.yaml`))) throw new Chyba(400, "kniha v indexu není");
    if (!(await pocitadlo(env, "zadosti", Number(env.ZADOSTI_ZA_DEN || 20)))) {
      throw new Chyba(429, "dnes už přišlo hodně žádostí; zkuste to prosím zítra");
    }
    const archiv = kniha.split("/")[0];
    const sama = (env.PRIPRAV_ARCHIVY || "vca").split(",").map(s => s.trim()).includes(archiv)
      && await pocitadlo(env, "pripravy", Number(env.PRIPRAV_ZA_DEN || 3));
    stav = sama ? "pripravuje" : "ceka-na-spravce";
    const telo = [
      `Žádost z formuláře na webu indexu (cist.html)${kdo ? `, čtenář: ${kdo}` : ""}.`, "",
      sama ? "Příprava knihy začala sama (štítek `připravit`)."
        : "Přípravu spustí správce štítkem `připravit`" + (archiv === "portafontium"
          ? " (u Porta fontium vždy správce)." : " (denní limit automatických příprav je vyčerpaný)."),
    ].join("\n");
    issue = await gh(env, `repos/${env.GITHUB_REPO}/issues`, {
      method: "POST", body: JSON.stringify({ title: `Čtu: ${kniha}`, body: telo, labels: ["čtu"] }),
    });
    // štítek zvlášť: jeho přidání vyvolá právě jednu událost „labeled“, na kterou čeká cteni-priprava.yml
    if (sama) {
      await gh(env, `repos/${env.GITHUB_REPO}/issues/${issue.number}/labels`, {
        method: "POST", body: JSON.stringify({ labels: ["připravit"] }),
      });
    }
  }
  if (adresa) {
    await env.EMAILY.put(`ceka:${issue.number}:pripraveno:${crypto.randomUUID()}`, JSON.stringify({ email: adresa, kniha }),
      { expirationTtl: 180 * DNI });
  }
  return { ok: true, issue: issue.number, stav };
}

// --- přepis (krok 2) ------------------------------------------------------------------------------------------------

export function overPrepis(text) {
  if (typeof text !== "string" || !text || text.length > MAX_PREPIS) throw new Chyba(400, "přepis chybí nebo je moc velký");
  const radky = text.replace(/\r\n?/g, "\n").replace(/\n+$/, "").split("\n");
  if (!/^radek\tucel\ttext(\t|$)/.test(radky[0])) throw new Chyba(400, "přepis nemá hlavičku formuláře");
  if (radky.length > 501) throw new Chyba(400, "přepis má víc než 500 řádků");
  if (text.includes("```")) throw new Chyba(400, "přepis obsahuje ```");
  return radky.join("\n");
}

async function prepis(data, env) {
  const kniha = String(data.kniha || ""), ruka = String(data.ruka || ""), cislo = Number(data.issue);
  if (!KNIHA.test(kniha) || !RUKA.test(ruka) || !Number.isInteger(cislo) || cislo <= 0) throw new Chyba(400, "neznámá kniha nebo ruka");
  const kdo = jmeno(data.jmeno);
  if (!kdo) throw new Chyba(400, "napište prosím své jméno, jak chcete být uvedeni v indexu");
  const adresa = email(data);
  const text = overPrepis(data.prepis);
  const issue = await gh(env, `repos/${env.GITHUB_REPO}/issues/${cislo}`);
  if (!issue || issue.pull_request || issue.state !== "open" || titulKnihy(issue.title) !== kniha
      || !(issue.labels || []).some(l => l.name === "čtu")) {
    throw new Chyba(400, "kniha už přepis nepřijímá");
  }
  const telo = `${ZNACKA_PREPISU}\nPřepis ruky **${ruka}** z formuláře na webu indexu.\nJméno: ${kdo}\n\n\`\`\`tsv\n${text}\n\`\`\`\n`;
  const k = await gh(env, `repos/${env.GITHUB_REPO}/issues/${cislo}/comments`, { method: "POST", body: JSON.stringify({ body: telo }) });
  if (adresa) {
    await env.EMAILY.put(`ceka:${cislo}:precteno:${crypto.randomUUID()}`, JSON.stringify({ email: adresa, kniha, ruka }),
      { expirationTtl: 365 * DNI });
  }
  return { ok: true, komentar: k.id };
}

// --- oznámení z workflow --------------------------------------------------------------------------------------------

function stejne(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let r = 0;
  for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
}

const ZPRAVY = {
  pripraveno: (z, odkaz) => ({
    predmet: `Kniha ${z.kniha} je připravená ke čtení`,
    text: `Dobrý den,\n\nkniha ${z.kniha}, o kterou jste požádal(a) na webu Indexu matrik, je připravená ke čtení. `
      + `Formulář s řádky k přepisu najdete zde:\n${odkaz}\n\nDěkujeme!\nIndex matrik`,
  }),
  precteno: (z, odkaz) => ({
    predmet: `Kniha ${z.kniha} je přečtená`,
    text: `Dobrý den,\n\nz řádků, které jste přepsal(a) v knize ${z.kniha}, se doladil čtecí model a výsledek je `
      + `v indexu. Jak model čte a celý strojově přečtený text najdete zde:\n${odkaz}\n\n`
      + `Děkujeme za vaši práci!\nIndex matrik`,
  }),
};

async function oznam(request, env) {
  const auth = request.headers.get("Authorization") || "";
  if (!env.OZNAM_TAJEMSTVI || !stejne(auth, `Bearer ${env.OZNAM_TAJEMSTVI}`)) throw new Chyba(401, "neoprávněno");
  const d = await jsonTelo(request, 10 * 1024);
  const cislo = Number(d.issue);
  if (!Number.isInteger(cislo) || !ZPRAVY[d.udalost]) throw new Chyba(400, "neznámé oznámení");
  const web = env.WEB || "https://pe-pan.github.io/matriky-index/";
  let odeslano = 0, ponechano = 0;
  let kurzor;
  do {
    const s = await env.EMAILY.list({ prefix: `ceka:${cislo}:${d.udalost}:`, cursor: kurzor });
    for (const { name } of s.keys) {
      const z = JSON.parse((await env.EMAILY.get(name)) || "null");
      if (!z) continue;
      if (d.udalost === "precteno" && Array.isArray(d.ruce) && z.ruka && !d.ruce.includes(z.ruka)) { ponechano++; continue; }
      const odkaz = d.udalost === "pripraveno" ? `${web}cist.html#cist`
        : `${web}cist.html#vysledek/${z.kniha}/${z.ruka || ""}`;
      if (await posliEmail(env, z.email, ZPRAVY[d.udalost](z, odkaz))) {
        await env.EMAILY.delete(name);
        odeslano++;
      } else {
        ponechano++;
      }
    }
    kurzor = s.list_complete ? undefined : s.cursor;
  } while (kurzor);
  return { ok: true, odeslano, ponechano };
}

async function posliEmail(env, komu, { predmet, text }) {
  const od = env.ODESILATEL || "";
  if (env.RESEND_API_KEY) {
    const r = await fetch("https://api.resend.com/emails", {
      method: "POST", headers: { Authorization: `Bearer ${env.RESEND_API_KEY}`, "Content-Type": "application/json" },
      body: JSON.stringify({ from: od, to: [komu], subject: predmet, text }),
    });
    return r.ok;
  }
  if (env.BREVO_API_KEY) {
    const m = od.match(/^\s*(.*?)\s*<([^>]+)>\s*$/);
    const r = await fetch("https://api.brevo.com/v3/smtp/email", {
      method: "POST", headers: { "api-key": env.BREVO_API_KEY, "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ sender: m ? { name: m[1], email: m[2] } : { email: od }, to: [{ email: komu }],
        subject: predmet, textContent: text }),
    });
    return r.ok;
  }
  return false;
}
