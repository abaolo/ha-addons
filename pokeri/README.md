# Pokeriturnaus

Turnauskello ja pelaajat television selaimeen (esim. Samsung Frame) ja hallinta puhelimella.

## Käyttö

1. Asenna lisäosa ja käynnistä se.
2. **Televisio:** avaa Samsungin selain (Internet) ja osoite `http://<home-assistantin IP>:8090`, esim.
   `http://192.168.1.166:8090`. Lisää se kirjanmerkiksi. Näkymä päivittyy itsestään.
   Äänimerkki tason vaihtuessa: paina kerran kaukosäätimellä oikean alakulman **🔔 Ota äänet käyttöön**
   (selain soittaa ääntä vasta painalluksen jälkeen; tarvitaan aina sivun latauksen jälkeen).
   Jos lumisade tai jouluvalot välkkyvät, käytä osoitetta `http://192.168.1.166:8090/?kevyt` (ilman animaatioita).
3. **Hallinta:** Home Assistantin sivupalkki → **Pokeri** (myös Tailscalen kautta).
   - Lisää pelaajat, aseta sisäänosto ja aloituspino, paina **Käynnistä**.
   - **Tippui** merkitsee sijoituksen, **Re-entry** palauttaa pelaajan (+sisäänosto) tason 4 loppuun asti,
     **Peru** korjaa vahingossa painetun.
   - Taso vaihtuu automaattisesti; **Tauko**, **⏮/⏭ Taso** ja **±1 min** ohjaavat kelloa.

Blindirakenne, re-entryn viimeinen taso ja palkintojen prosentit muutetaan kohdassa *Asetukset*.
Tila säilyy uudelleenkäynnistyksissä (`/data/turnaus.json`).

Hallinta osoitteessa `http://<ip>:8090/hallinta` toimii kotiverkossa ilman kirjautumista. Jos haluat estää sen,
anna lisäosan asetukseen `hallinta_pin` koodi; Home Assistantin sivupalkin kautta PIN-koodia ei kysytä.
