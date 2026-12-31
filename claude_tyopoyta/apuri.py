"""Paneelin mobiiliapuri: lähettää tekstiä ja näppäimiä tmux-päätteeseen ja poimii päätteen linkit.
Kuuntelee vain kontin sisällä (127.0.0.1:7682); nginx välittää /api/-polun Home Assistantin ingressistä."""
import json
import re
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TARGET = "claude"  # tmux-istunnon aktiivinen ikkuna
RC_WINDOW = "claude:etaohjaus"
SIZES = {"puhelin": (450, 800), "tietokone": (1280, 800)}
SIZE_FILE = "/data/naytto.txt"
ENV_X = {**__import__("os").environ, "DISPLAY": ":99"}


def set_display(name: str) -> None:
    """Vaihtaa virtuaalinäytön ja Chromium-ikkunan koon (noVNC seuraa x11vnc:n -xrandr-asetuksella)."""
    w, h = SIZES[name]
    mode = f"{w}x{h}"
    if mode not in subprocess.run(["xrandr"], env=ENV_X, capture_output=True, text=True, timeout=10).stdout:
        subprocess.run(["xrandr", "--newmode", mode, "0", str(w), "0", "0", "0", str(h), "0", "0", "0"],
                       env=ENV_X, timeout=10)
        subprocess.run(["xrandr", "--addmode", "screen", mode], env=ENV_X, timeout=10)
    subprocess.run(["xrandr", "--output", "screen", "--mode", mode], env=ENV_X, timeout=10)
    ids = subprocess.run(["xdotool", "search", "--onlyvisible", "--class", "chromium"], env=ENV_X,
                         capture_output=True, text=True, timeout=10).stdout.split()
    for wid in ids:
        subprocess.run(["xdotool", "windowsize", wid, str(w), str(h), "windowmove", wid, "0", "0"],
                       env=ENV_X, timeout=10)
    with open(SIZE_FILE, "w") as f:
        f.write(name)


def current_display() -> str:
    try:
        return open(SIZE_FILE).read().strip() or "tietokone"
    except OSError:
        return "tietokone"
KEYS = {"y", "n", "Enter", "Escape", "Up", "Down", "Left", "Right", "Tab", "BTab", "C-c", "C-d", "BSpace", "Space"}
URLCHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~:/?#[]@!$&'()*+,;=%")


def tmux(*args: str) -> str:
    return subprocess.run(["tmux", *args], capture_output=True, text=True, timeout=10).stdout


def links() -> list[str]:
    """Poimii päätteestä osoitteet. Kapealla puhelinnäytöllä pitkä linkki rivittyy, joten rivitetyt palat
    kootaan takaisin yhdeksi: https://-alusta eteenpäin ja seuraavat rivit, joissa on vain URL-merkkejä
    (ei välilyöntejä). tmux -J ei aina yhdistä sovelluksen omaa rivitystä, siksi kootaan itse."""
    text = tmux("capture-pane", "-p", "-S", "-400", "-t", TARGET)
    lines = text.split("\n")
    frags = []
    i = 0
    while i < len(lines):
        m = re.search(r"https?://", lines[i])
        if not m:
            i += 1
            continue
        frag = lines[i][m.start():].rstrip()
        j = i + 1
        while j < len(lines) and len(frag) < 4000:
            s = lines[j].strip()
            if s and " " not in s and all(c in URLCHARS for c in s):
                frag += s  # rivitetyn osoitteen jatko (ei välilyöntejä, pelkkiä URL-merkkejä)
                j += 1
            else:
                break
        frags.append(frag.rstrip(".,);]"))
        i = j if j > i + 1 else i + 1
    seen, out = set(), []
    for url in reversed(frags):  # uusin ensin
        if url not in seen:
            seen.add(url)
            out.append(url)
    return out[:20]


class Handler(BaseHTTPRequestHandler):
    def _json(self, code: int, data) -> None:
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path.rstrip("/").endswith("/linkit"):
            return self._json(200, {"linkit": links()})
        if self.path.rstrip("/").endswith("/naytto"):
            return self._json(200, {"koko": current_display()})
        if self.path.rstrip("/").endswith("/etaohjaus"):
            windows = tmux("list-windows", "-t", "claude", "-F", "#{window_name}").split()
            if "etaohjaus" not in windows:
                return self._json(200, {"kaynnissa": False, "teksti": ""})
            text = tmux("capture-pane", "-p", "-J", "-S", "-60", "-t", RC_WINDOW)
            return self._json(200, {"kaynnissa": True, "teksti": text.rstrip()})
        self._json(404, {"virhe": "tuntematon"})

    def do_POST(self) -> None:
        try:
            data = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except ValueError:
            return self._json(400, {"virhe": "virheellinen pyyntö"})
        if self.path.rstrip("/").endswith("/laheta"):
            text = str(data.get("teksti", ""))[:20000]
            if text:
                tmux("send-keys", "-t", TARGET, "-l", "--", text)
            if data.get("enter", True):
                tmux("send-keys", "-t", TARGET, "Enter")
            return self._json(200, {"ok": True})
        if self.path.rstrip("/").endswith("/naytto"):
            name = str(data.get("koko", ""))
            if name not in SIZES:
                return self._json(400, {"virhe": "tuntematon koko"})
            set_display(name)
            return self._json(200, {"koko": name})
        if self.path.rstrip("/").endswith("/nappi"):
            key = str(data.get("nappi", ""))
            if key not in KEYS:
                return self._json(400, {"virhe": "näppäin ei sallittu"})
            tmux("send-keys", "-t", RC_WINDOW if data.get("ikkuna") == "etaohjaus" else TARGET, key)
            return self._json(200, {"ok": True})
        self._json(404, {"virhe": "tuntematon"})

    def log_message(self, *args) -> None:  # ei pyyntölokia
        pass


def confirm_remote_control() -> None:
    """Asetus etaohjaus on käyttäjän suostumus: vastataan etäohjauksen käyttöönottokysymykseen "y".
    Muihin kysymyksiin ei vastata automaattisesti (Etäohjaus-näkymän painikkeet)."""
    while True:
        time.sleep(3)
        try:
            if "etaohjaus" not in tmux("list-windows", "-t", "claude", "-F", "#{window_name}").split():
                continue
            tail = tmux("capture-pane", "-p", "-t", RC_WINDOW).rstrip().splitlines()[-3:]
            if any("Enable Remote Control? (y/n)" in line for line in tail):
                tmux("send-keys", "-t", RC_WINDOW, "y", "Enter")
                time.sleep(10)
        except Exception:
            pass


if __name__ == "__main__":
    threading.Thread(target=confirm_remote_control, daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", 7682), Handler).serve_forever()
