"""Pokeriturnauksen kello ja pelaajat.

TV-näkymä:  http://<home-assistant>:8090/         (kotiverkosta, ilman kirjautumista; vain luku)
Hallinta:   Home Assistantin sivupalkki → Pokeri   (ingress, HA-kirjautuminen)
            tai http://<home-assistant>:8090/hallinta (vaatii PIN-koodin, jos asetus hallinta_pin on annettu)

Tila tallentuu /data/turnaus.json-tiedostoon, joten turnaus jatkuu lisäosan uudelleenkäynnistyksen jälkeen.
Kello lasketaan palvelimella: kun taso loppuu, seuraava alkaa automaattisesti.
"""
import json
import os
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DATA = Path(os.environ.get("POKERI_DATA", "/data"))
STATE_FILE = DATA / "turnaus.json"
WWW = Path(__file__).parent / "www"
PORT = int(os.environ.get("POKERI_PORT", "8090"))


def read_options() -> dict:
    try:
        return json.loads((DATA / "options.json").read_text())
    except (OSError, ValueError):
        return {}


PIN = str(read_options().get("hallinta_pin") or "").strip()

# Oletusrakenne: tasot 1–4 ilman antea, re-entry sulkeutuu tason 4 jälkeen, sitten big blind ante.
DEFAULT_LEVELS = [
    (1, 2, 0), (2, 4, 0), (3, 6, 0), (4, 8, 0),
    (5, 10, 10), (10, 20, 20), (15, 30, 30), (20, 40, 40), (30, 60, 60), (40, 80, 80),
    (50, 100, 100), (75, 150, 150), (100, 200, 200), (150, 300, 300), (200, 400, 400),
    (300, 600, 600), (400, 800, 800), (500, 1000, 1000), (750, 1500, 1500), (1000, 2000, 2000),
]


def new_state() -> dict:
    return {
        "nimi": "Pokeriturnaus",
        "buyin": 20,
        "aloituspino": 200,
        "reentry_taso": 4,  # re-entry sallittu tämän tason loppuun asti
        "palkinnot": [50, 30, 20],  # prosentteina potista
        "tasot": [{"sb": sb, "bb": bb, "ante": a, "min": 20} for sb, bb, a in DEFAULT_LEVELS],
        "pelaajat": [],
        "kello": {"taso": 0, "kaynnissa": False, "alkoi": None, "jaljella": 20 * 60},
        "versio": 0,
    }


lock = threading.Lock()


def load() -> dict:
    try:
        s = json.loads(STATE_FILE.read_text())
        if isinstance(s, dict) and "tasot" in s:
            return s
    except (OSError, ValueError):
        pass
    return new_state()


state = load()


def save() -> None:
    state["versio"] = state.get("versio", 0) + 1
    tmp = STATE_FILE.with_suffix(".tmp")
    DATA.mkdir(parents=True, exist_ok=True)
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1))
    tmp.replace(STATE_FILE)


def level_seconds(i: int) -> int:
    levels = state["tasot"]
    return int(levels[min(i, len(levels) - 1)]["min"] * 60)


def remaining() -> float:
    k = state["kello"]
    if k["kaynnissa"] and k["alkoi"] is not None:
        return level_seconds(k["taso"]) - (time.time() - k["alkoi"])
    return float(k["jaljella"])


def tick() -> bool:
    """Siirtää kelloa eteenpäin, jos taso on loppunut. Palauttaa True, jos tila muuttui."""
    k = state["kello"]
    changed = False
    while k["kaynnissa"] and remaining() <= 0:
        if k["taso"] >= len(state["tasot"]) - 1:  # viimeinen taso jatkuu, kello pysähtyy nollaan
            k["kaynnissa"], k["jaljella"], k["alkoi"] = False, 0, None
        else:
            over = -remaining()
            k["taso"] += 1
            k["alkoi"] = time.time() - over
        changed = True
    return changed


def set_level(i: int) -> None:
    k = state["kello"]
    k["taso"] = max(0, min(i, len(state["tasot"]) - 1))
    if k["kaynnissa"]:
        k["alkoi"] = time.time()
    else:
        k["jaljella"] = level_seconds(k["taso"])


def active_players() -> list:
    return [p for p in state["pelaajat"] if not p.get("ulkona")]


def reentry_open() -> bool:
    return state["kello"]["taso"] < int(state.get("reentry_taso", 0))


def public_state() -> dict:
    tick()
    entries = sum(p.get("entries", 1) for p in state["pelaajat"])
    left = len(active_players())
    pool = entries * float(state.get("buyin") or 0)
    payouts = [round(pool * pct / 100, 2) for pct in state.get("palkinnot") or []]
    return {**state, "nyt": time.time(), "jaljella": max(0.0, remaining()), "pelaajia_jaljella": left,
            "sisaanostot": entries, "potti": pool, "palkintosummat": payouts,
            "keskipino": round(entries * float(state.get("aloituspino") or 0) / left) if left else 0,
            "reentry_auki": reentry_open()}


def player(pid: str) -> dict:
    p = next((p for p in state["pelaajat"] if p["id"] == pid), None)
    if p is None:
        raise ValueError("Pelaajaa ei löytynyt.")
    return p


def act(a: dict) -> None:
    """Hallinnan toiminnot. Virhe nostaa ValueErrorin, jonka viesti näytetään hallinnassa."""
    tick()
    do = a.get("tee")
    k = state["kello"]
    if do == "lisaa_pelaaja":
        name = " ".join(str(a.get("nimi", "")).split())[:30]
        if not name:
            raise ValueError("Anna pelaajan nimi.")
        if any(p["nimi"].lower() == name.lower() for p in state["pelaajat"]):
            raise ValueError(f"{name} on jo listalla.")
        state["pelaajat"].append({"id": uuid.uuid4().hex[:8], "nimi": name, "entries": 1, "ulkona": False,
                                  "sija": None})
    elif do == "poista_pelaaja":
        p = player(a["id"])
        state["pelaajat"].remove(p)
    elif do == "tippui":
        p = player(a["id"])
        if p["ulkona"]:
            raise ValueError(f"{p['nimi']} on jo ulkona.")
        p["sija"] = len(active_players())
        p["ulkona"] = True
        p["tippui"] = time.time()
    elif do == "palauta":  # virheellinen tippuminen peruttu
        p = player(a["id"])
        if not p["ulkona"]:
            raise ValueError(f"{p['nimi']} on jo pelissä.")
        lost = p["sija"]
        p["ulkona"], p["sija"] = False, None
        for q in state["pelaajat"]:  # paremmat sijat pysyvät, huonommat siirtyvät
            if q["ulkona"] and q["sija"] is not None and lost is not None and q["sija"] < lost:
                q["sija"] += 1
    elif do == "re_entry":
        p = player(a["id"])
        if not reentry_open():
            raise ValueError("Re-entry on suljettu.")
        if not p["ulkona"]:
            raise ValueError(f"{p['nimi']} on vielä pelissä.")
        lost = p["sija"]
        p["ulkona"], p["sija"] = False, None
        p["entries"] = p.get("entries", 1) + 1
        for q in state["pelaajat"]:
            if q["ulkona"] and q["sija"] is not None and lost is not None and q["sija"] < lost:
                q["sija"] += 1
    elif do == "kaynnista":
        if not k["kaynnissa"]:
            k["alkoi"] = time.time() - (level_seconds(k["taso"]) - k["jaljella"])
            k["kaynnissa"] = True
    elif do == "tauko":
        if k["kaynnissa"]:
            k["jaljella"] = max(0, round(remaining()))
            k["kaynnissa"], k["alkoi"] = False, None
    elif do == "seuraava":
        set_level(k["taso"] + 1)
    elif do == "edellinen":
        set_level(k["taso"] - 1)
    elif do == "aika":
        delta = int(a.get("sekunnit") or 0)
        if k["kaynnissa"]:
            k["alkoi"] += delta
        else:
            k["jaljella"] = max(0, min(level_seconds(k["taso"]), k["jaljella"] + delta))
    elif do == "asetukset":
        for key, conv in (("nimi", lambda v: str(v)[:40] or "Pokeriturnaus"), ("buyin", float),
                          ("aloituspino", int), ("reentry_taso", int)):
            if key in a:
                state[key] = conv(a[key])
        if "palkinnot" in a:
            pct = [float(x) for x in a["palkinnot"] if float(x) > 0]
            if pct and abs(sum(pct) - 100) > 0.5:
                raise ValueError(f"Palkintojen prosenttien summa on {sum(pct):g}, pitää olla 100.")
            state["palkinnot"] = pct
        if "tasot" in a:
            levels = []
            for lv in a["tasot"]:
                sb, bb, ante, mins = int(lv["sb"]), int(lv["bb"]), int(lv.get("ante") or 0), float(lv.get("min") or 20)
                if sb <= 0 or bb <= 0 or mins <= 0:
                    raise ValueError("Blindien ja keston pitää olla positiivisia.")
                levels.append({"sb": sb, "bb": bb, "ante": ante, "min": mins})
            if not levels:
                raise ValueError("Tasoja pitää olla vähintään yksi.")
            state["tasot"] = levels
            if k["taso"] >= len(levels):
                set_level(len(levels) - 1)
            if not k["kaynnissa"]:
                k["jaljella"] = min(k["jaljella"], level_seconds(k["taso"]))
    elif do == "nollaa":  # uusi turnaus samoilla asetuksilla ja pelaajilla
        for p in state["pelaajat"]:
            p.update(entries=1, ulkona=False, sija=None)
        state["kello"] = {"taso": 0, "kaynnissa": False, "alkoi": None, "jaljella": level_seconds(0)}
    elif do == "tyhjenna_pelaajat":
        state["pelaajat"] = []
    else:
        raise ValueError("Tuntematon toiminto.")
    save()


class Handler(BaseHTTPRequestHandler):
    def via_ingress(self) -> bool:
        # Home Assistantin ingress lisää otsakkeen; pyyntö on silloin jo tunnistettu HA:n kirjautumisella
        return bool(self.headers.get("X-Ingress-Path"))

    def send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def json(self, code: int, data) -> None:
        self.send(code, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def file(self, name: str) -> None:
        path = (WWW / name).resolve()
        if WWW.resolve() not in path.parents or not path.is_file():
            return self.send(404, b"Ei loydy", "text/plain")
        ctype = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8"}.get(path.suffix, "application/octet-stream")
        self.send(200, path.read_bytes(), ctype)

    def do_GET(self) -> None:
        path = self.path.split("?")[0]
        if path.endswith("/api/tila"):
            with lock:
                return self.json(200, public_state())
        if path in ("/", "/index.html"):
            return self.file("hallinta.html" if self.via_ingress() else "tv.html")
        if path.rstrip("/") in ("/hallinta", "/hallinta.html"):
            return self.file("hallinta.html")
        if path.rstrip("/") in ("/tv", "/tv.html"):
            return self.file("tv.html")
        return self.file(path.lstrip("/"))

    def do_POST(self) -> None:
        if not self.path.split("?")[0].endswith("/api/toiminto"):
            return self.json(404, {"virhe": "Ei löydy"})
        if PIN and not self.via_ingress() and self.headers.get("X-Pin", "") != PIN:
            return self.json(403, {"virhe": "Väärä tai puuttuva PIN-koodi."})
        try:
            data = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            with lock:
                act(data)
                return self.json(200, public_state())
        except (ValueError, KeyError, TypeError) as e:
            return self.json(400, {"virhe": str(e) or "Virheellinen pyyntö."})

    def log_message(self, *args) -> None:
        pass


def ticker() -> None:
    """Tallentaa tason vaihdot, vaikka kukaan ei katsoisi sivua."""
    while True:
        time.sleep(1)
        with lock:
            if tick():
                save()


if __name__ == "__main__":
    threading.Thread(target=ticker, daemon=True).start()
    print(f"Pokeriturnaus: TV-näkymä portissa {PORT}, hallinta Home Assistantin sivupalkissa"
          + (" (PIN-koodi käytössä suoralle hallinnalle)" if PIN else ""), flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
