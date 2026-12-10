# Prostředník formuláře na webu (Cloudflare Worker)

Formulář cesty 3 na webu indexu ([`web/cist.html`](../../web/cist.html), na webu `cist.html`) je pro čtenáře bez
účtu na GitHubu. Statická stránka na GitHub Pages sama do repozitáře nic zapsat nemůže, proto odesílá žádosti
o knihu a hotové přepisy sem, na malý program u Cloudflare ([`worker.js`](worker.js)):

| adresa | kdo volá | co udělá |
|---|---|---|
| `POST /zadost` | formulář, krok 1 | ověří, že odesílá člověk (Turnstile), že kniha je v indexu; založí issue „Čtu: <archiv>/<kniha>“ (nebo vrátí otevřené) a u VČA přidá štítek `připravit` (nejvýš `PRIPRAV_ZA_DEN` knih denně; Porta fontium vždy správce) |
| `POST /prepis` | formulář, krok 2 | ověří člověka a tvar přepisu; vloží do issue knihy komentář se značkou `<!-- cteni-prepis-web -->`, řádkem `Jméno:` a blokem ```` ```tsv ````; dál ho převezme `cteni-prepis.yml` |
| `POST /oznam` | workflow (`cteni-priprava.yml`, `cteni-zverejneno.yml`) s tajemstvím | pošle čekající e-maily čtenářů („kniha je připravená“, „kniha je přečtená“) a adresy smaže |

E-mail čtenáře zůstává jen v úložišti KV prostředníka (ne na GitHubu, ne v datech indexu) a po odeslání zprávy se
smaže; nejpozději po 180 dnech (žádost) nebo roce (přepis) vyprší sám. Bez nastavené rozesílací služby se e-maily
neposílají a vše ostatní funguje.

Zkouška bez Cloudflare a GitHubu: `node tools/cteni_relay/zkouska.js`.

## Nastavení (jednou, správce)

Pořadí je důležité: GitHub App → Cloudflare → proměnné repozitáře. Hodnoty označené ✎ si poznamenejte.

### 1. GitHub App (bot, který zakládá issue a komentáře)

1. GitHub → Settings → Developer settings → GitHub Apps → **New GitHub App**.
   - GitHub App name: např. `matriky-index-prepis` (musí být jedinečné na GitHubu) ✎
   - Homepage URL: `https://pe-pan.github.io/matriky-index/`
   - Webhook: **odškrtnout** „Active“.
   - Repository permissions: **Issues: Read and write**, **Contents: Read-only** (Metadata: Read-only přidá GitHub sám).
   - Where can this GitHub App be installed: **Only on this account**.
2. Create GitHub App. Na stránce aplikace si poznamenejte **App ID** ✎ a dole **Generate a private key**: stáhne
   se soubor `.pem` (klíč nikomu neposílejte a necommitujte).
3. V levém menu **Install App** → Install u účtu `pe-pan` → **Only select repositories** → `matriky-index` →
   Install. Adresa stránky pak končí `/settings/installations/<číslo>`: to číslo je **Installation ID** ✎
4. Jméno bota pro workflow je jméno aplikace s příponou `[bot]`, např. `matriky-index-prepis[bot]` ✎

### 2. Cloudflare

1. Účet na [dash.cloudflare.com](https://dash.cloudflare.com/sign-up) (bezplatný tarif stačí).
2. **Turnstile** → Add widget: název `Index matrik`, hostname `pe-pan.github.io`, režim **Managed**.
   Poznamenejte **Site Key** ✎ (veřejný) a **Secret Key** ✎ (tajný).
3. **Storage & Databases → KV** → Create namespace `prepis-emaily`.
4. **Workers & Pages** → Create → Worker (Hello World) → název `prepis-matriky` → Deploy → **Edit code**:
   celý obsah souboru `worker.js` z tohoto adresáře vložit místo ukázky → Deploy. Adresa workeru je
   `https://prepis-matriky.<váš-subdomén>.workers.dev` ✎
5. Worker → Settings → **Bindings** → Add → KV namespace: Variable name `EMAILY`, namespace `prepis-emaily`.
6. Worker → Settings → **Variables and Secrets** → Add:

   | název | typ | hodnota |
   |---|---|---|
   | `GITHUB_REPO` | Text | `pe-pan/matriky-index` |
   | `POVOLENY_PUVOD` | Text | `https://pe-pan.github.io` |
   | `WEB` | Text | `https://pe-pan.github.io/matriky-index/` |
   | `GH_APP_ID` | Text | App ID z kroku 1 |
   | `GH_INSTALLATION_ID` | Text | Installation ID z kroku 1 |
   | `PRIPRAV_ARCHIVY` | Text | `vca` (archivy, kde žádost spustí přípravu sama) |
   | `PRIPRAV_ZA_DEN` | Text | `3` |
   | `ZADOSTI_ZA_DEN` | Text | `20` |
   | `GH_APP_KEY` | Secret | celý obsah souboru `.pem` včetně řádků `-----BEGIN …` a `-----END …` |
   | `TURNSTILE_SECRET` | Secret | Secret Key z kroku 2 |
   | `OZNAM_TAJEMSTVI` | Secret | dlouhý náhodný řetězec ✎ (viz níže), stejný jako tajemství `CTENI_OZNAM` na GitHubu |

   Každá změna proměnných, tajemství nebo vazeb vytvoří u Cloudflare novou verzi workeru, kterou je ještě potřeba
   nasadit: záložka **Deployments** → u nejnovější verze ⋯ → **Deploy** (Promote) na 100 %. Dokud běží starší
   verze, prostředník změny nevidí (bez `TURNSTILE_SECRET` odpovídá „odesílání ještě není zapnuté“).

   Náhodný řetězec v PowerShellu:
   `$b = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); -join ($b | % { $_.ToString('x2') })`

   Kdo raději používá příkazovou řádku: ve složce `tools/cteni_relay` doplní `wrangler.toml` (ID aplikace, ID KV)
   a spustí `npx wrangler deploy`, tajemství `npx wrangler secret put GH_APP_KEY` atd.

### 3. GitHub: proměnné, tajemství a štítky repozitáře

Repozitář → Settings → Secrets and variables → Actions:

- Variables: `CTENI_RELAY_URL` = adresa workeru, `TURNSTILE_SITEKEY` = Site Key, `CTENI_BOT` = jméno bota
  (`…[bot]`).
- Secrets: `CTENI_OZNAM` = stejný řetězec jako `OZNAM_TAJEMSTVI` u workeru.

Štítky `připravit` a `trénovat` (jednou; každý příkaz zvlášť):

```
gh label create "připravit" --repo pe-pan/matriky-index --color 5319E7 --description "Správce: GitHub stáhne knihu a připraví podklady k přepisu (cesta 3 v CTENI-KNIHY.md)"
gh label create "trénovat" --repo pe-pan/matriky-index --color 006B75 --description "Správce: GitHub doladí model na převzatých přepisech a přečte knihu (cesta 3 v CTENI-KNIHY.md)"
```

Pak spusťte workflow **Webová stránka (GitHub Pages)** ručně (Actions → Run workflow): `cist.html` dostane adresu
prostředníka a klíč Turnstile a začne odesílat.

### 4. E-maily (nepovinné)

Bez tohoto kroku se e-maily neposílají; formulář se na ně ptá dál a adresy po čase vyprší.

- **Brevo** (bez vlastní domény): účet na brevo.com, ověřit odesílací adresu (Senders), vytvořit API key (SMTP &
  API). U workeru Secret `BREVO_API_KEY` a Text `ODESILATEL` = `Index matrik <ověřená@adresa>`.
- **Resend** (potřebuje vlastní doménu ověřenou v DNS): u workeru Secret `RESEND_API_KEY` a Text `ODESILATEL`
  = `Index matrik <prepis@vase-domena.cz>`.

### Zkouška po nastavení

1. Na `https://pe-pan.github.io/matriky-index/cist.html` → Vybrat knihu → u malé knihy VČA „Chci číst tuto knihu“.
   V repozitáři vznikne issue „Čtu: vca/…“ od bota se štítkem `připravit` a spustí se příprava.
2. Po přípravě je kniha v kroku 2; přepis odeslaný z formuláře se objeví jako komentář bota a do pár minut ho
   převezme `cteni-prepis.yml` (pull request z větve `cteni-<issue>`).
3. Správce dá štítek `trénovat`; po sloučení pull requestu přijde čtenáři e-mail (je-li nastavený) a na webu je
   stránka výsledku (`cist.html#vysledek/<archiv>/<kniha>/<ruka>`).
