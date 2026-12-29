# CLAUDE.md

Home Assistant -lisäosarepositorio (`repository.yaml` + lisäosakansiot `whatsapp_agent/`, `claude_tyopoyta/`, `pokeri/`).
Home Assistant lukee repon `main`-haarasta. Lisäosat näkyvät HA:ssa kohdassa *Apps*.
Repo on julkinen: älä lisää tänne mitään yksityistä.

## Home Assistant -ympäristö

- Home Assistant OS, Gigabyte BRIX (amd64), `http://192.168.1.166:8123`, Samba `\\192.168.1.166\share`.
- Zigbee: SMLIGHT SLZB-MR3U `192.168.1.167`, ZHA `socket://192.168.1.167:7638`, kanava 15.
- Laitteet: Aqara T1 -anturit, Aqara-vuotovahti, Shelly Gen4 (WiFi).

## WhatsApp Agent (`whatsapp_agent/`)

- Docker `python:3.12-slim-bookworm`, `agent.py` + `run.sh` (S-kaupat-selaimen virtuaalinäyttö, VNC, noVNC-paneeli).
- WhatsApp: `neonize==0.15.0` (async `neonize.aioze`), linkitetty laite. Linkitys puhelinnumerolla, kun asetus
  `agentin_numero` on annettu: `wa.PairPhone` → 8-merkkinen koodi paneeliin (`whatsapp-code.txt`), ei QR:ää eikä
  toista laitetta. Muuten QR-koodi → `/share/agent/whatsapp_qr.png` ja Kotiapuri-selain-paneeliin (`qr.html`,
  etälinkitys Tailscalen yli). Paneeli (`novnc-index.html`/`paneeli-pois/index.html`) on iframe-ohjain, joka
  vaihtaa itsestään linkitysnäkymän ja S-kaupat-selaimen välillä (pollaa koodi-/QR-tiedostoja 3 s välein);
  koodi/QR säilyy linkitysjaksojen yli, poistetaan vasta `on_connected`/`on_paired`. Uloskirjautuessa istunto poistetaan ja uusi QR/koodi,
  istunto `/data/whatsapp.sqlite3`. Prepaid-numero, koska tapa rikkoo WhatsAppin ehtoja.
- LLM: Claude API, malli asetuksesta `model`.
- Ääniviestit: `transcribe()`, Groq Whisper large-v3 (ilmainen) tai OpenAI, asetukset `stt_palvelu`, `stt_api_key`.
- Home Assistant API: `http://supervisor/core/api` + `SUPERVISOR_TOKEN`.
- Google-kalenteri suoraan (`google_*`, tapahtumien värit): device flow, refresh token `/data/google.json`,
  asetukset `google_client_id`, `google_client_secret`; värisäännöt `asetukset/kalenteri.md`.
- Varaukset: päämalli antaa selaustehtävän `selain_tehtava`-työkalulla edulliselle mallille (`selain_malli`, Haiku),
  joka ajaa `selain_*`-perustyökalut omassa keskustelussaan (tiivis sivunäkymä `compact_snapshot`). Selain oma välilehti. Maksupainikkeet estetty; lopullinen
  vahvistus vaatii `selain_pyyda_vahvistus` + käyttäjän uuden viestin (`confirm_asked`, `turn_no`). Yhteystiedot
  asetuksista paikkamerkeillä {NIMI} {PUHELIN} {SAHKOPOSTI}.
- Sähkönkulutus: `energy_update` kirjautuu EnergiaOnlineen (asetukset `energia_*`) lisäosan selaimessa, muuttaa sivun
  oman kulutuspyynnön aikavälin (`page.route`) ja tuo päiväarvot tilastoon `whatsapp_agent:sahkonkulutus`
  (`recorder/import_statistics`), kerran päivässä. Salasana peitetään selaimen näkymistä. Lisäksi PT15M/PT1H
  viimeiset 31 pv → `/data/energia_tunnit.json` (UTC-tuntiavaimet), tilasto tunneittain täysiltä päiviltä, `energia_tunnit`.
- Ulkolämpötila: Ilmatieteen laitoksen avoin data (`opendata.fmi.fi`, ei avainta, asetus `saa_paikka`, oletus `koti` = HA:n `zone.home`), päivän
  keski/min/max tunneittaisesta t2m:stä (koordinaateilla havainnot bbox-alueelta, ennuste latlon; lähin asema; UTC-palat 144 h, puolitus "Too long" -virheellä) tilastoon `whatsapp_agent:ulkolampotila` ja `/data/lampotila.json`; ennuste ~10 pv. `energia_arvio`
  sovittaa kWh = perus + kerroin × max(0, 17 °C − T) ja ennustaa kulutuksen. Sisälämpötilat HA:n antureista.
- Arkiostokset (tilaus 2 vk välein = reseptilistat + arkiostokset): `skaupat_arkiehdotus` laskee koodissa
  (`arki_suggest`) tilaushistoriasta (`ostokset/tilaukset/*.json`) ryhmittäin kulutustahdin (6 viim. ostoa),
  säännöllisyyden, varaston tilauspäivänä ja kausituotteet. Vanhoista tilauksista vähennetään niissä tilatut
  reseptit (`arki_daily_items`: ≥60 % listan EANeista tilauksessa); pelkät reseptituotteet pois, ellei >60 %
  tilauksista tai `arki`. Agentin omat listat (`own_lists`) eivät ole reseptejä.
  Erikoistilaukset (merkityt `erikois` tai >1,8× mediaanikoko, ellei `normaali`) pois laskennasta; ostomäärät
  rajataan 2× mediaaniin; rivikohtainen luotettavuus (ostokerrat, osuus tilauksista, määrien vaihtelu).
  Ei ehdoteta: kertaostokset, 2 vanhaa ostoa, lopetetut (≥3 ja ≥2,5/osuus tilausta ilman), kauden ulkopuoliset
  (vasta vuoden datalla), `pois`. Ryhmän sisällä uusin ostettu EAN ensin (esim. vaippakoko vaihtunut). Ryhmät ja palaute `ostokset/arkiostokset.json` (`skaupat_arkiryhmat`, `skaupat_arkipalaute`).
  Ehdotuksen alkuun toimitusjakson ruokalista (`menu_for`: ruokalistat/VVVV-vkoNN-NN.md, jakso alkaa toimitus-
  tai seuraavalla viikolla), jotta sovitut ruoat tulevat tilaukseen. Ruokalista tallennetaan jo ehdotuksena
  ('Tila: ehdotus' → 'Tila: hyväksytty'), jotta kaikki keskustelut tietävät, mistä on puhuttu.
- Tiedostot: `/share/agent` (reseptit/, asetukset/, ruokalistat/, saapuneet/, ostokset/).
- Keskusteluhistoria: `/data/historia/` (säilyy uudelleenkäynnistyksissä ja päivityksissä). Lyhennys koon mukaan
  (`MAX_HISTORY_CHARS`): ensin vanhojen vuorojen työvaiheet tiivistetään, vasta sitten vanhimmat vuorot pois.
  Prompt caching (`cache_control` ylätasolla, ttl 1h) pitää historian kulut kurissa. Mainitsemattomat ryhmäviestit
  ohittavat ensin halvan vahdin (`gate_says_for_agent`, Haiku, ei historiaa); vasta sitten päämalli.

## Claude-työpöytä (`claude_tyopoyta/`)

- Docker `node:22-bookworm-slim`: Claude Code (npm), `@playwright/mcp` (`playwright-mcp --cdp-endpoint`), Chromium
  Xvfb:llä (CDP 9222 vain kontissa), x11vnc + websockify (6081), ttyd 1.7.7 (GitHub-julkaisu, sha256) + tmux (7681),
  nginx yhdistää ingressiin 8099 (`/vnc/`, `/terminal/`, `/api/` = `apuri.py` 7682: tekstin/näppäinten lähetys tmuxiin ja
  linkkien poiminta mobiilille; sallittu vain 172.30.32.2). `BROWSER`/`xdg-open` → `avaa-selaimessa.sh` (lisäosan Chromium). Näytön koko puhelin 450x800 /
  tietokone 1280x800: xrandr + xdotool (`apuri.set_display`), x11vnc `-xrandr`, valinta `/data/naytto.txt`.
- Ei `homeassistant_api`/`hassio_api`/`share`: vain `addon_config` (`/config` = työkansio, `CLAUDE.md` ja `.mcp.json`
  kopioidaan jos puuttuvat) ja `/data` (HOME, Chromium-profiili). Asetus `etaohjaus` → `claude remote-control`.
- Agentti ei ohita kuvavarmenteita: käyttäjä hoitaa ne paneelissa.

## Pokeriturnaus (`pokeri/`)

- `python:3.12-alpine`, `server.py` (stdlib), tila `/data/turnaus.json`, kello palvelimella (taso vaihtuu itsestään).
- Portti 8090: `/` = TV-näkymä (joulutyyli, lumisade canvas), `/hallinta` (PIN `hallinta_pin`, jos annettu);
  ingress (HA-kirjautuminen) näyttää hallinnan. API `api/tila`, `api/toiminto` ({tee: ...}).

## Säännöt

- Aina kun muutat lisäosan kansion tiedostoja: nosta sen `config.yaml`:n `version`-kentän
  patch-numeroa, aja `python -m py_compile whatsapp_agent/agent.py`, commit ja push. Ilman versionnostoa
  Home Assistant ei näe päivitystä. Päivitys näkyy HA:ssa vasta, kun muutos on `main`-haarassa.
- Älä koskaan lisää koodiin API-avaimia, puhelinnumeroita tai muita salaisuuksia. Ne kuuluvat lisäosan asetuksiin.
- Pidä agentti yhdessä tiedostossa niin kauan kuin se on järkevää. Käyttöliittymäteksteissä ja kehotteissa
  käytetään suomea.
- Älä laajenna `ALLOWED_SERVICE_DOMAINS`-listaa (erityisesti lock, alarm_control_panel tai homeassistant)
  kysymättä käyttäjältä.
  Lisätty käyttäjän päätöksellä (12/2026): `vacuum` (vain `VACUUM_SERVICES`, ei send_command) ja `select`
  (vain `select_option` imurilaitteen omille valinnoille, `vacuum_select_check`).
- Älä muuta `system_prompt()`-tekstiä ajon aikana (ei kellonaikoja tms.) äläkä muokkaa keskusteluhistorian
  keskeltä: uusien mallien ajattelulohkot on sidottu system promptiin ja aiempiin viesteihin, ja muutos
  aiheuttaa 400-virheen ("Invalid `signature` in `thinking` block"). Muuttuva tieto käyttäjän viestin alkuun.
- Tiedostotyökalujen pitää käyttää `safe_path()`-funktiota (rajaus `/share/agent`-kansioon).
- Ostoksia tai maksuja ei koskaan automatisoida loppuun asti. Agentti saa koota ostoskorin, mutta käyttäjä
  maksaa itse.

## Kehitysjono (käyttäjän pyynnöstä)

1. Vianetsintä ensikäynnistyksessä (neonize-yhteys, QR) lokin perusteella.
2. PDF- ja kuvatiedostojen lukeminen (document/image block), esim. resepti kuvasta → `reseptit/*.md`.
3. Keskusteluhistorian tallennus: tehty (0.6.4), `/data/historia/<keskustelu>.json`, lohkot JSON-muodossa.
4. Ajastetut viestit: tehty (0.16.0), työkalut `ajastus_lisaa/listaa/poista`, tiedosto `asetukset/ajastukset.json`,
   `scheduler_loop` 30 s välein, myöhästynyt ajetaan 30 min sisällä, ehdon täyttymättä mallin vastaus HILJAA = ei viestiä.
5. S-kaupat (0.6.0, käyttäjän päätös ja hyväksyntä): lisäosan oma Chromium virtuaalinäytöllä, käyttäjä kirjautuu
   itse ingress-paneelissa (noVNC), agentti tekee GraphQL-kyselyt s-kaupat.fi-välilehdeltä (`sk_call`,
   s-kaupat-mcp:n malli). Rajat: agentti ei kirjaudu, ei ratkaise kuvavarmenteita, ei naamioi selainta, ei tilaa
   eikä maksa; kirjoittaa vain ostoslistoja ja poistaa vain itse luomansa. Testattu testipalvelimella, ei vielä
   oikeaa kauppaa vasten.
6. Hälytysten välitys WhatsAppiin (vuotovahti ym.).
