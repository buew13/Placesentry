# PlaceSentry — Deutsch

PlaceSentry ist ein lokales, schreibgeschütztes Prüfwerkzeug für Roblox-Szenen.
Es findet mögliche Probleme vor dem Spieltest: überlappende Teile, blockierte
Durchgänge, kleine Schaltflächen, Interaktionshinweise und hohe Teilezahlen.

## Schnellstart

Python 3.10 oder neuer genügt. Lade das Repository herunter oder klone es:

```sh
git clone https://github.com/buew13/Placesentry.git
cd Placesentry
python placesentry.py examples/demo.rbxlx --config examples/config.json --lang de
```

Speichere für dein eigenes Spiel eine XML-Kopie aus Roblox Studio (.rbxlx oder
.rbxmx). Passe den Dateipfad an. Den HTML-Bericht kannst du im Browser öffnen:

```sh
python placesentry.py werkstatt.rbxlx --lang de --html > bericht.html
```

Für Binärdateien (.rbxl/.rbxm) kannst du eine kompatible lokale Lune-Anwendung
mit `--lune` angeben. Die [Konfiguration](configuration.md) beschreibt Grenzen
und Prüfregeln.

## Ergebnisse verstehen

Die Ergebnisse sind statische Prüfbefunde, keine bestätigten Spielfehler oder
FPS-Messungen. Nutze die Instanzpfade, um einzelne Objekte in Studio zu prüfen.

`--lang de` übersetzt Text- und HTML-Berichte. JSON-Schema, Regel-IDs, Befunddetails
und Instanzpfade bleiben für die Automatisierung stabil. Hilfe und
Fehlerausgaben der Kommandozeile sind derzeit auf Englisch.

[English README](../README.md) · [Türkçe](quickstart.tr.md) · [Español](quickstart.es.md)
