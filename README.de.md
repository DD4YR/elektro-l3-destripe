# Elektro-L3 RDAS Streifenkorrektur

[English version](README.md)

Entfernt die festen senkrechten Streifen aus den VIS-Bildern des MSU-GS auf Elektro-L3, die über RDAS empfangen und mit
[SatDump](https://github.com/SatDump/SatDump) dekodiert wurden. Auf Wunsch startet das Programm danach den
[rdas_layer_aligner](https://github.com/Digitelektro/rdas_layer_aligner) von Digitelektro mit den korrigierten Bildern.

![Vorher und nachher](images/before_after.png)

*Sahara, 28.12.2026, 12:59 UTC, Originalgröße. Der Ausschnitt liegt ganz in VIS1, und dieser Tag wurde für die
VIS1-Tabellen nicht verwendet. Nur für die Darstellung wurden die Kanäle ausgerichtet, der Kontrast verstärkt und das
Bild nach Norden gedreht.*

## Was das Programm macht

1. Es prüft, ob die Aufnahme vollständig und unbearbeitet ist und von Elektro-L3 stammt.
2. Es schreibt korrigierte Kopien der sechs VIS-Bilder in einen **neuen** Ordner. Die Originalbilder werden nur gelesen.
3. Mit `--aligner` startet es den rdas_layer_aligner für die Kopien und beendet sich danach.

Das ausgerichtete Produkt öffnest du selbst in SatDump. Farbkomposite erstellt dieses Programm nicht.

Jede Sensorspalte hat einen eigenen kleinen Helligkeitsfehler. Er wird mit festen Tabellen Pixel für Pixel entfernt:
`Wert = black + (DN - black - offset) / gain`. Es wird nichts geglättet, die Schärfe bleibt also erhalten.

## Gültigkeit der Tabellen

- **Satellit:** Die Tabellen gelten **nur für Elektro-L3**. Andere Satelliten haben andere Sensoren und brauchen eigene
  Tabellen.
- **Gemessen im Dezember 2026:** Die Spaltenfehler stammen aus den Aufnahmen vom 16., 19., 22. und 25. Dezember, jeweils
  12:59 UTC. Die Naht zwischen VIS1 und VIS2 wurde mit Aufnahmen von sieben Tagen zwischen dem 19. und 29. Dezember
  angeglichen.
- **Im Frühjahr neu prüfen:** Bei allen diesen Aufnahmen war der Satellit gleich ausgerichtet. Nach seiner
  jahreszeitlichen Drehung um 180 Grad im Frühjahr müssen die Tabellen neu geprüft und vielleicht neu gemessen werden.

## Installation

Nötig sind Python 3 mit NumPy und Pillow, etwa 1,5 GB freier Arbeitsspeicher und 3 GB freier Plattenplatz.

Linux:

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Windows (PowerShell, im Projektordner):

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Der Aligner liegt **nicht bei**. Für ausgerichtete Bilder musst du ihn nach der Anleitung in
[seinem Repository](https://github.com/Digitelektro/rdas_layer_aligner) selbst bauen. Die Anleitung beschreibt derzeit
nur das Bauen wie unter Linux.

## Benutzung

Gib den Aufnahmeordner an, in dem `MSUGS_VIS1` und `MSUGS_VIS2` liegen.

Linux:

```sh
.venv/bin/python elektro_l3_destripe.py "pfad/zur/aufnahme" --aligner pfad/zu/rdas_layer_aligner/build/rdas_aligner
```

Windows (PowerShell), nur Streifen entfernen:

```powershell
.\.venv\Scripts\python.exe elektro_l3_destripe.py "pfad\zur\aufnahme"
```

Das Ergebnis landet in `<Aufnahme>_destriped` neben der Aufnahme. Als zweites Argument kannst du einen anderen Ordner
angeben. Er darf noch nicht existieren.

Mit Aligner öffnest du danach `MSUGS_VIS_Aligned/product.cbor` aus dem Ausgabeordner in SatDump.
**Ohne `--aligner` werden nur die Streifen entfernt.** Die Kanäle sind dann noch gegeneinander verschoben, und ein
Farbkomposit passt nicht zusammen.

| Option | Bedeutung |
| --- | --- |
| `--aligner PROGRAMM` | Pfad zum Programm `rdas_aligner` |
| `--aligner-dir ORDNER` | Ordner mit der `config.json` des Aligners, falls er nicht von selbst gefunden wird |
| `--skip-sensor-check` | Prüfung auf Elektro-L3 auslassen, nur wenn du dir beim Satelliten sicher bist |

**„NOTE: no config.json found next to the aligner“:** Der Aligner braucht seine `config.json` in dem Ordner, in dem er
läuft. Dieses Programm sucht sie neben `rdas_aligner` und einen Ordner darüber.

- **Harmlos**, wenn das Programm am Ende `Done.` meldet. Das ist zum Beispiel so, wenn `--aligner` auf ein Startskript
  zeigt, das selbst in den richtigen Ordner wechselt.
- **`--aligner-dir` verwenden**, wenn der Aligner danach scheitert (Rückgabewert 3). Gib den Ordner an, in dem die
  `config.json` des Aligners liegt, meist der Hauptordner von rdas_layer_aligner:
  `--aligner-dir pfad/zu/rdas_layer_aligner`

Rückgabewerte: 0 = fertig, 1 = Fehler, nichts geschrieben, 2 = falscher Aufruf, 3 = Bilder korrigiert, aber der Aligner
ist gescheitert. Die Meldungen des Programms sind auf Englisch.

## Prüfungen

Das Programm bricht mit einer Meldung ab, wenn Dateien fehlen oder beschädigt sind, wenn ein Bild nicht 6004 x 17200
Pixel in 16 Bit Graustufen hat oder wenn die Bilder schon korrigiert sind.

SatDump schreibt in `dataset.json` unter Umständen nur „ELEKTRO-L“ ohne Nummer. Deshalb vergleicht das Programm zusätzlich
das Dunkelmuster des Sensors mit den Tabellen. Nachts kann Streulicht diese Prüfung unmöglich machen.

## Bekannte Grenzen

- **Kanal 1 in dunklen Bereichen:** Nahe der Tag-Nacht-Grenze wird er kaum oder gar nicht besser, sehr dunkle Stellen
  können sogar etwas schlechter werden. Der Dunkelwert des Sensors wandert über den Tag, die Tabellen kennen aber nur den
  Stand von 12:59 UTC.
- Die Tabellen gelten nur für einen bestimmten Satelliten und Zeitraum, siehe [Gültigkeit](#gültigkeit-der-tabellen).
- Schwache breite Bänder können stellenweise übrig bleiben.
- **Naht zwischen VIS1 und VIS2:** Der Helligkeitssprung wird mit festen Werten korrigiert. Kleine Unterschiede können
  bleiben, vor allem in Kanal 3, je nach Uhrzeit und Untergrund.
- Infrarotkanäle werden nicht bearbeitet.

Reststreifen in Prozent der Bildhelligkeit, Original -> korrigiert. Gemessen an 18 Tagesaufnahmen (05:59 bis 18:59 UTC)
vom 26. und 28. Dezember 2026. Diese Tage wurden nicht für die Spaltenfehler verwendet, nur zum Angleichen der Naht:

| Helligkeit über dem Dunkelwert | Kanal 1 | Kanal 2 | Kanal 3 |
| --- | --- | --- | --- |
| über 100 DN | 1,05 -> 0,35 | 1,27 -> 0,13 | 1,60 -> 0,28 |
| 30 bis 100 DN | 1,42 -> 0,52 | 1,54 -> 0,27 | 2,85 -> 0,64 |
| 10 bis 30 DN | 2,90 -> 2,59 | 3,21 -> 1,08 | 6,93 -> 2,95 |

## Was getestet ist

Getestet unter Ubuntu 24.04 mit Python 3.12, NumPy 1.26 und Pillow 10.2, wenn nicht anders angegeben:

- Streifenkorrektur einer vollständigen Aufnahme. Alle sechs Bilder sind pixelgleich mit denen des Skripts, auf dem
  dieses Programm beruht. Dessen Ausgabe lief erfolgreich durch den echten Aligner und SatDump.
- Dieses Programm zusammen mit dem echten Aligner, mit derselben Aufnahme am 30. Dezember 2026: Rückgabewert 0, alle vier
  ausgerichteten Dateien wurden geschrieben.
- Windows mit Python 3.12.6, ohne Aligner: Schnelltests bestanden, und alle sechs korrigierten Bilder derselben Aufnahme
  sind pixelgleich mit denen unter Linux.
- Sensorprüfung mit einer Tages-, einer Abend- und einer Mitternachtsaufnahme. Gespiegelte und schon korrigierte Bilder
  wurden abgelehnt.
- Fehlermeldungen bei fehlenden, beschädigten und unpassenden Dateien.

**Nicht getestet:**

- **Der Aligner unter Windows.** Dort wurde nur die Streifenkorrektur getestet.
- Aufnahmen mit einem unveränderten SatDump. Alle Testdaten stammen von einer Station mit bladeRF und FPGA-Demodulation.
- Das Ablehnen echter Bilder anderer Satelliten, es lagen keine vor.
- macOS und andere Versionen von Python, NumPy oder Pillow.

Schnelle Tests ohne Satellitendaten:

```sh
.venv/bin/python -m unittest discover tests
```

Windows (PowerShell):

```powershell
.\.venv\Scripts\python.exe -m unittest discover tests
```

## Dank

- An **Digitelektro** für [rdas_layer_aligner](https://github.com/Digitelektro/rdas_layer_aligner) und
  [FPGA-Demod](https://github.com/Digitelektro/FPGA-Demod)
- An die **Entwickler von SatDump** für [SatDump](https://github.com/SatDump/SatDump)

Dies ist ein unabhängiges Projekt. Es enthält keine Software aus diesen Projekten.

## Lizenz

[MIT](LICENSE). Für rdas_layer_aligner und SatDump gelten deren eigene Lizenzen.
