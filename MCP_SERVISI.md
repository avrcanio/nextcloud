# Evidencija MCP servisa

Stanje provjereno 27. 11. 2026. na ovom serveru. Ovo je pregled servisa čiji
naziv ili Docker slika sadrži `mcp`; nije automatsko otkrivanje svih mogućih
MCP implementacija. Podaci se mogu promijeniti nakon zadnje provjere.

## Nextcloud MCP servisi

Svi navedeni Nextcloud servisi koriste OAuth i Streamable HTTP na putanji
`/mcp`, zasebnog Nextcloud korisnika i vlastitu pohranu tokena. Prava u tablici
su **Nextcloud prava dijeljenja**, provjerena na navedenim mapama. OAuth scopeovi,
ograničenja aplikacijske lozinke i MCP alati također mogu ograničiti radnje.

| Servis / mapa | MCP URL | Korisnik | ID mape / dijeljenja | Prava dijeljenja |
|---|---|---|---|---|
| Vice Bralić | https://mcp.cloud.finestar.hr/mcp | `chatgpt-mcp` | `118851` / `7` | čitanje, stvaranje, uređivanje (`7`) |
| Ryanair | https://mcp-ryanair.cloud.finestar.hr/mcp | `chatgpt-ryanair` | `118960` / `8` | čitanje, stvaranje, uređivanje (`7`) |
| Dalekopro | https://mcp-dalekopro.cloud.finestar.hr/mcp | `chatgpt-dalekopro` | `119020` / `9` | čitanje, stvaranje, uređivanje, brisanje i dijeljenje (`31`) |
| SimeSupe | https://mcp-simesupe.cloud.finestar.hr/mcp | `chatgpt-simesupe` | `121708` / `11` | čitanje, stvaranje, uređivanje i brisanje (`15`) |
| ToniSupe | https://mcp-tonisupe.cloud.finestar.hr/mcp | `chatgpt-tonisupe` | `121815` / `12` | čitanje, stvaranje, uređivanje i brisanje (`15`) |
| skyecc spis | https://mcp-skyecc.cloud.finestar.hr/mcp | `chatgpt-skyecc` | `122165` / `13` | čitanje, stvaranje, uređivanje (`7`) |
| Finestar_vozila | https://mcp-finestarvozila.cloud.finestar.hr/mcp | `chatgpt-finestarvozila` | `122629` / `15` | čitanje, stvaranje, uređivanje (`7`) |

Mapa `Finestar_vozila` nalazi se unutar `/finstar_uvoz`; novom računu dijeljena
je samo ta podmapa. Nema pravo brisanja ni daljnjeg dijeljenja. Odobrenje prije
stvarnog brisanja može biti dogovor u razgovoru, ali samo po sebi nije tehničko
ograničenje na MCP-u ili Nextcloudu.

### Konfiguracija i vjerodajnice

- Compose datoteka: `/opt/stacks/nextcloud/docker-compose.yml`. Nazivi servisa
  su `nextcloud-mcp`, `nextcloud-mcp-ryanair`, `nextcloud-mcp-dalekopro`,
  `nextcloud-mcp-simesupe`, `nextcloud-mcp-tonisupe`, `nextcloud-mcp-skyecc` i
  `nextcloud-mcp-finestarvozila`.
- Za `nextcloud-mcp` datoteke su `.mcp.env`, `.mcp-account.env` i direktorij
  `docker-data/mcp/`. Ostali koriste `.mcp-<sufiks>.env`,
  `.mcp-<sufiks>-account.env` i `docker-data/mcp-<sufiks>/`; neki imaju i
  zasebnu `.mcp-<sufiks>-app.env`. Te datoteke sadrže tajne, moraju ostati izvan
  Gita i ne smiju se unositi u ovu evidenciju. Čuvati ih zajedno s enkripcijskim
  ključem i sigurnosnim kopijama trajne pohrane.
- Vice Bralić i Ryanair koriste `ghcr.io/cbcoutinho/nextcloud-mcp-server:latest`;
  preostalih pet koristi `nextcloud-mcp-dalekopro-upload:diag-c639e23`. Tag
  `latest` nije nepromjenjiva verzija; pri nadogradnjama zabilježiti digest.
- Dalekopro ima u `MCP_UPLOAD_SOURCE_HOSTS` odobren točan hostname
  `oaisdmntprnortheu.blob.core.windows.net`. Za Finestar_vozila odobreni su točno
  `oaisdmntprnortheu.blob.core.windows.net` i
  `oaisdmntprukwest.blob.core.windows.net`. Za SimeSupe, ToniSupe i skyecc
  popis izvora je prazan. Kod Vice Bralić i Ryanair ta varijabla
  nije postavljena; funkcionalnost provjeriti prema njihovoj verziji slike.
  Ne dodavati domene niti mijenjati SSRF zaštitu bez odobrenja.
- Nextcloud servisima upravlja se iz `/opt/stacks/nextcloud`; svaki servis
  provjeravati i po potrebi pokretati zasebno kako se ne bi dirale druge veze.

```bash
cd /opt/stacks/nextcloud
docker compose ps
curl --fail https://mcp-finestarvozila.cloud.finestar.hr/health/ready
# Primjer: ponovo pokreni samo odabrani servis, kada je to potrebno.
docker compose up -d --no-deps nextcloud-mcp-finestarvozila
```

Pri dodavanju u ChatGPT koristi pripadajući URL, OAuth i točan Nextcloud račun.
Za prvi login pod posebnim računom može pomoći privatni prozor preglednika.
Provjeri stvarno povezivanje i dostupne alate nakon promjena.

## Ostali pronađeni MCP servisi na hostu

| Kontejner | Projekt / konfiguracija | Javni hostname | Zatečeno stanje |
|---|---|---|---|
| `mailserver-mail-mcp` | `mailserver`, `/opt/stacks/mailserver/compose.yaml` | `mail-mcp.finestar.hr` | radi; nema Docker healthcheck |

Za mail MCP pregledani su samo Docker metapodaci; putanja MCP endpointa,
prava i prijava nisu ovdje provjereni. Njime se ne upravlja iz Nextcloud Composea.

## Održavanje evidencije

Kad se servis doda, ukloni ili promijeni, ažuriraj datum, URL, korisnika,
dijeljenu mapu, prava, sliku i posebne postavke. Prije zaključka o ograničenju
pristupa provjeri stvarne Nextcloud shareove i OAuth konfiguraciju. Ne zapisuj
lozinke, app passworde, tokene ni OAuth tajne. Zasebno zabilježi datum i opseg
provedenih provjera; provjera dostupnosti ne potvrđuje sve korisničke radnje.
