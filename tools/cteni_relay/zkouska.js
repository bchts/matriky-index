// Zkouška prostředníka (worker.js) bez Cloudflare a bez GitHubu: fetch, KV a klíč aplikace jsou podvržené.
//   node tools/cteni_relay/zkouska.js
import { generateKeyPairSync, createVerify } from "node:crypto";
import worker, { jmeno, pkcs8, overPrepis } from "./worker.js";

const { privateKey, publicKey } = generateKeyPairSync("rsa", {
  modulusLength: 2048,
  privateKeyEncoding: { type: "pkcs1", format: "pem" },
  publicKeyEncoding: { type: "spki", format: "pem" },
});

let chyb = 0;
function over(podminka, popis) {
  console.log(`${podminka ? "ok   " : "CHYBA "}${popis}`);
  if (!podminka) chyb++;
}

function kv() {
  const m = new Map();
  return {
    m,
    async get(k) { return m.has(k) ? m.get(k) : null; },
    async put(k, v) { m.set(k, v); },
    async delete(k) { m.delete(k); },
    async list({ prefix }) { return { keys: [...m.keys()].filter(k => k.startsWith(prefix)).map(name => ({ name })), list_complete: true }; },
  };
}

const gh = { issues: [], komentare: [], emaily: [], dalsi: 101, knihy: new Set(["vca/abc", "vca/def", "portafontium/xyz"]) };
const json = (d, s = 200) => new Response(JSON.stringify(d), { status: s, headers: { "Content-Type": "application/json" } });

globalThis.fetch = async (url, volby = {}) => {
  url = String(url);
  const metoda = volby.method || "GET";
  if (url.startsWith("https://challenges.cloudflare.com/")) return json({ success: volby.body.get("response") === "ok" });
  if (url.endsWith("/app/installations/7/access_tokens")) {
    const [h, p, s] = volby.headers.Authorization.slice(7).split(".");
    const v = createVerify("RSA-SHA256");
    v.update(`${h}.${p}`);
    const platny = v.verify(publicKey, Buffer.from(s, "base64url"));
    const iss = JSON.parse(Buffer.from(p, "base64url")).iss;
    return platny && iss === "42" ? json({ token: "tkn", expires_at: new Date(Date.now() + 3600e3).toISOString() }) : json({}, 401);
  }
  if (url === "https://api.resend.com/emails") { gh.emaily.push(JSON.parse(volby.body)); return json({ id: "e" }); }
  const m = url.match(/^https:\/\/api\.github\.com\/repos\/o\/r\/(.*)$/);
  if (!m) throw new Error(`nečekaný dotaz ${url}`);
  if (volby.headers.Authorization !== "Bearer tkn") return json({}, 401);
  const c = m[1];
  if (c.startsWith("contents/knihy/")) return gh.knihy.has(c.slice(15).replace(/\/kniha\.yaml$/, "")) ? json({}) : json({}, 404);
  if (c.startsWith("issues?")) return json(gh.issues.filter(i => i.state === "open"));
  if (c === "issues" && metoda === "POST") {
    const d = JSON.parse(volby.body);
    const i = { number: gh.dalsi++, title: d.title, body: d.body, state: "open", labels: d.labels.map(name => ({ name })) };
    gh.issues.push(i);
    return json(i, 201);
  }
  let mm = c.match(/^issues\/(\d+)\/labels$/);
  if (mm && metoda === "POST") {
    const i = gh.issues.find(x => x.number === +mm[1]);
    i.labels.push(...JSON.parse(volby.body).labels.map(name => ({ name })));
    return json(i.labels);
  }
  mm = c.match(/^issues\/(\d+)$/);
  if (mm) { const i = gh.issues.find(x => x.number === +mm[1]); return i ? json(i) : json({}, 404); }
  mm = c.match(/^issues\/(\d+)\/comments$/);
  if (mm && metoda === "POST") { gh.komentare.push({ issue: +mm[1], ...JSON.parse(volby.body) }); return json({ id: 555 }, 201); }
  throw new Error(`nečekaný dotaz ${metoda} ${url}`);
};

const env = {
  GITHUB_REPO: "o/r", POVOLENY_PUVOD: "https://pe-pan.github.io", GH_APP_ID: "42", GH_INSTALLATION_ID: "7",
  GH_APP_KEY: privateKey, TURNSTILE_SECRET: "s", OZNAM_TAJEMSTVI: "tajne", PRIPRAV_ARCHIVY: "vca", PRIPRAV_ZA_DEN: "1",
  ZADOSTI_ZA_DEN: "20", RESEND_API_KEY: "re", ODESILATEL: "Index matrik <prepis@example.org>",
  WEB: "https://pe-pan.github.io/matriky-index/", EMAILY: kv(),
};

async function posli(cesta, data, { puvod = "https://pe-pan.github.io", hlavicky = {}, metoda = "POST" } = {}) {
  const r = await worker.fetch(new Request(`https://prepis.example.workers.dev${cesta}`, {
    method: metoda, headers: { Origin: puvod, "Content-Type": "application/json", ...hlavicky },
    body: metoda === "POST" ? JSON.stringify(data) : undefined,
  }), env);
  return { kod: r.status, data: metoda === "OPTIONS" ? null : await r.json(), cors: r.headers.get("Access-Control-Allow-Origin") };
}

let r = await posli("/zadost", null, { metoda: "OPTIONS" });
over(r.kod === 204 && r.cors === "https://pe-pan.github.io", "OPTIONS: CORS jen pro web indexu");
r = await posli("/zadost", { kniha: "vca/abc", turnstile: "ok" }, { puvod: "https://jinde.example" });
over(r.kod === 403, "žádost z cizí stránky se odmítne");
r = await posli("/zadost", { kniha: "vca/abc", turnstile: "spatne" });
over(r.kod === 403 && gh.issues.length === 0, "neprošlé ověření Turnstile: nic se nezaloží");
r = await posli("/zadost", { kniha: "vca/abc", turnstile: "ok", jmeno: "Jan <b>Novák</b> @x", email: "jan@example.org", souhlas: true });
let i = gh.issues[0];
over(r.kod === 200 && r.data.stav === "pripravuje" && i.title === "Čtu: vca/abc"
  && i.labels.map(l => l.name).join() === "čtu,připravit" && i.body.includes("Jan b Novák b x") && !i.body.includes("@"),
  "žádost o knihu VČA: issue se štítky čtu a připravit, jméno očištěné");
over(!i.body.includes("jan@example.org") && [...env.EMAILY.m.values()].some(v => v.includes("jan@example.org")),
  "e-mail jen v KV, ne v issue");
r = await posli("/zadost", { kniha: "vca/abc", turnstile: "ok" });
over(r.data.stav === "uz-cte" && r.data.issue === i.number && gh.issues.length === 1, "tutéž knihu podruhé: stejné issue");
r = await posli("/zadost", { kniha: "vca/def", turnstile: "ok" });
over(r.data.stav === "ceka-na-spravce" && gh.issues[1].labels.length === 1, "denní limit příprav: další kniha čeká na správce");
r = await posli("/zadost", { kniha: "portafontium/xyz", turnstile: "ok" });
over(r.data.stav === "ceka-na-spravce" && gh.issues[2].body.includes("Porta fontium"), "Porta fontium vždy se správcem");
r = await posli("/zadost", { kniha: "vca/neni", turnstile: "ok" });
over(r.kod === 400, "kniha, která v indexu není, se odmítne");
r = await posli("/zadost", { kniha: "../../etc", turnstile: "ok" });
over(r.kod === 400, "nesmyslná kniha se odmítne");
r = await posli("/zadost", { kniha: "vca/abc", turnstile: "ok", email: "a@b.cz" });
over(r.kod === 400, "e-mail bez souhlasu se odmítne");

const tsv = "radek\tucel\ttext\tjistota\tvyradit\tpoznamka\n0001L_00\ttrenink\tPokrztien gest\tjistá\t\t\n";
r = await posli("/prepis", { kniha: "vca/abc", ruka: "r4", issue: i.number, jmeno: "Marie Dvořáková", prepis: tsv,
  turnstile: "ok", email: "marie@example.org", souhlas: true });
const k = gh.komentare[0];
over(r.kod === 200 && k.issue === i.number && k.body.startsWith("<!-- cteni-prepis-web -->")
  && k.body.includes("Jméno: Marie Dvořáková") && k.body.includes("```tsv\nradek\tucel") && !k.body.includes("marie@"),
  "přepis: komentář se značkou, jménem a blokem tsv, bez e-mailu");
r = await posli("/prepis", { kniha: "vca/abc", ruka: "r4", issue: i.number, jmeno: "", prepis: tsv, turnstile: "ok" });
over(r.kod === 400, "přepis bez jména se odmítne");
r = await posli("/prepis", { kniha: "vca/abc", ruka: "r4", issue: i.number, jmeno: "Eva", prepis: "nesmysl", turnstile: "ok" });
over(r.kod === 400, "přepis bez hlavičky se odmítne");
r = await posli("/prepis", { kniha: "vca/def", ruka: "r4", issue: i.number, jmeno: "Eva", prepis: tsv, turnstile: "ok" });
over(r.kod === 400, "přepis do issue jiné knihy se odmítne");
r = await posli("/prepis", { kniha: "vca/abc", ruka: "r4", issue: i.number, jmeno: "Eva", prepis: tsv + "```\n", turnstile: "ok" });
over(r.kod === 400 && gh.komentare.length === 1, "přepis s ``` se odmítne");

r = await posli("/oznam", { issue: i.number, udalost: "pripraveno" }, { hlavicky: { Authorization: "Bearer spatne" } });
over(r.kod === 401 && gh.emaily.length === 0, "oznámení se špatným tajemstvím se odmítne");
r = await posli("/oznam", { issue: i.number, udalost: "pripraveno" }, { hlavicky: { Authorization: "Bearer tajne" } });
over(r.data.odeslano === 1 && gh.emaily[0].to[0] === "jan@example.org" && gh.emaily[0].text.includes("cist.html#cist"),
  "oznámení o připravené knize: e-mail s odkazem");
r = await posli("/oznam", { issue: i.number, udalost: "precteno", ruce: ["r6"] }, { hlavicky: { Authorization: "Bearer tajne" } });
over(r.data.odeslano === 0 && r.data.ponechano === 1, "oznámení pro jinou ruku: e-mail počká");
r = await posli("/oznam", { issue: i.number, udalost: "precteno", ruce: ["r4"] }, { hlavicky: { Authorization: "Bearer tajne" } });
over(r.data.odeslano === 1 && gh.emaily[1].text.includes("cist.html#vysledek/vca/abc/r4")
  && ![...env.EMAILY.m.keys()].some(x => x.startsWith("ceka:")), "oznámení o přečtené knize: e-mail a adresa smazaná");

over(jmeno("<script>alert(1)</script>") === "script alert script", "jméno jen z písmen");
over(jmeno("1 2 3") === "", "jméno bez písmen je prázdné");
over(pkcs8("-----BEGIN PRIVATE KEY-----\nAAEC\n-----END PRIVATE KEY-----").length === 3, "klíč PKCS#8 zůstane, jak je");
let vyhozeno = false;
try { overPrepis("radek\tucel\ttext\n" + "x\n".repeat(600)); } catch { vyhozeno = true; }
over(vyhozeno, "přepis nad 500 řádků se odmítne");

console.log(chyb ? `\n${chyb} chyb` : "\nvšechno prošlo");
process.exit(chyb ? 1 : 0);
