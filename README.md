# logi-rgb

Ein kleiner Ersatz für OpenRGB, der nur zwei Geräte steuert: die
**Logitech G810 Orion Spectrum** und die **Logitech G502**. Er setzt dein
Beleuchtungsprofil, zum Beispiel dein OpenRGB-Profil „Hannes“, und zwar
automatisch bei jedem Umschalten am KVM-Switch, beim Systemstart und nach dem Standby.

- Eine einzige Python-Datei, ohne Abhängigkeiten: kein OpenRGB, kein hidapi, kein Qt.
- Übernimmt vorhandene OpenRGB-Profile mit `logi-rgb import Hannes`.
- Färbt nichts um, solange kein Profil eingerichtet ist.

## Installation auf CachyOS / Arch

Auf jedem Rechner im Terminal (funktioniert auch in der fish-Shell):

```sh
curl -fsSL https://raw.githubusercontent.com/hanneshoerti/Logitech-RGB/main/cachyos-install.sh | sh
```

Das Skript lädt den aktuellen Stand von GitHub und baut daraus ein Paket
(dauert ein paar Sekunden). Dann installiert es das Paket mit `pacman`, räumt eine
eventuell vorhandene ältere Handinstallation (`install.sh`) auf und übernimmt
dein OpenRGB-Profil **Hannes**. Für ein anderes Profil schreibst du dessen Namen ans Ende:
`... | sh -s -- MeinProfil`. Starte das Skript als normaler Benutzer, nach dem
sudo-Passwort fragt es selbst.

Für ein **Update** führst du denselben Befehl noch einmal aus. Deine Konfiguration bleibt dabei erhalten.

Alternativ kannst du das Paket selbst bauen:

```sh
git clone https://github.com/hanneshoerti/Logitech-RGB.git
cd Logitech-RGB
makepkg -si
sudo logi-rgb import Hannes
```

Entfernen: `sudo pacman -R logi-rgb`

**OpenRGB bitte abschalten** (Autostart bzw. `openrgb.service`), sonst
überschreibt es das Profil. Das Paket warnt dich, wenn OpenRGB läuft.

## Andere Distributionen

```sh
git clone https://github.com/hanneshoerti/Logitech-RGB.git
cd Logitech-RGB
sudo ./install.sh
sudo logi-rgb import Hannes
```

## Bedienung

```sh
logi-rgb import --list       # zeigt alle gefundenen OpenRGB-Profile
sudo logi-rgb import Hannes  # übernimmt ein Profil nach /etc/logi-rgb.conf und setzt es sofort
logi-rgb list                # zeigt die erkannten Geräte
logi-rgb apply               # setzt das Profil erneut (macht udev automatisch)
logi-rgb -v apply            # dasselbe, zeigt alle Pakete (Fehlersuche)
logi-rgb test ff0000         # färbt zum Test alles rot
sudo logi-rgb save           # speichert das Profil zusätzlich im Gerät (selten benutzen)
```

### Das Profil auf alle Rechner bringen

`import` sucht die OpenRGB-Profile aller Benutzer:
`~/.config/OpenRGB/profiles/*.json` und die Flatpak-Variante.
Wenn das Profil „Hannes“ nur auf einem Rechner liegt, importierst du es dort
und kopierst `/etc/logi-rgb.conf` auf die anderen Rechner. Danach dort `sudo logi-rgb apply` ausführen.

Was der Import übernimmt:
- **Farben jeder einzelnen Taste**, das Logo, die Statusleuchten und die Medientasten.
  Die häufigste Farbe wird zur Grundfarbe, die übrigen Tasten stehen einzeln in `[keyboard.keys]`.
- Bei der Maus die Hauptfarbe und die Logofarbe.
- Die Effekte `Static`, `Direct`, `Breathing`, `Spectrum Cycle` und `Off` samt Geschwindigkeit und Helligkeit.
- Wellen- und Ripple-Effekte gibt es in logi-rgb nicht. Dann übernimmt der Import die Tastenfarben statisch und gibt einen Hinweis aus.

Profile im alten OpenRGB-0.9-Format (`.orp`) liest logi-rgb nicht direkt.
Starte OpenRGB 1.x einmal, dann wandelt es sie in `.json` um.

## Konfiguration von Hand

Du kannst `/etc/logi-rgb.conf` auch selbst bearbeiten. Eine Vorlage mit allen
Optionen liegt unter `/usr/share/doc/logi-rgb/logi-rgb.conf.example`.

```ini
[keyboard]
effect = static        ; static | breathing | cycle | off
color  = 00a0ff        ; RRGGBB
logo   = ffffff
layout = de            ; Tastennamen nach deutscher Beschriftung

[keyboard.keys]
wasd       = ff3000
indicators = ffffff

[mouse]
effect = static
color  = 00a0ff
logo   = 00a0ff
```

## Warum nicht einfach OpenRGB?

Am 1. September 2026, kurz vor OpenRGB 1.0, haben die Entwickler den eigenen
G810-Treiber entfernt. Seitdem läuft die G810 über einen neuen allgemeinen Treiber
(„Logitech HID++ 2.0“), in dem für die G810 noch ein offenes `FIXME` steht. Eine
Korrektur für die G810 kam erst nach dem Release von 1.1.

logi-rgb sendet der G810 genau dieselben Pakete wie der alte, funktionierende Treiber.
Die Tests prüfen das Byte für Byte.

## So funktioniert die Automatik

1. Du schaltest am KVM um, und die Geräte melden sich per USB neu an.
2. Die udev-Regel startet `logi-rgb@hidrawN.service`.
3. Der Dienst wartet 1,5 Sekunden und setzt dann das Profil. Bei Fehlern versucht er es bis zu dreimal.
4. Nach dem Standby setzt `logi-rgb-resume.service` das Profil erneut.

Protokoll ansehen: `journalctl -u 'logi-rgb@*' -n 30`

## Unterstützte Geräte

| Gerät | USB-ID |
|---|---|
| G810 Orion Spectrum | 046d:c331, 046d:c337 |
| G502 Proteus Spectrum | 046d:c332 |
| G502 HERO | 046d:c08b |
| G502 Lightspeed (Kabel / Funk) | 046d:c08d, 046d:407f |
| G502 X PLUS (Kabel / Funk) | 046d:c095, 046d:4099 |
| Lightspeed-Empfänger | 046d:c539, 046d:c547 |

## Entwicklung

```sh
python3 -B tests/test_logi_rgb.py
```

Die Tests simulieren die Geräte, man braucht also keine Hardware. Bei jedem
Push auf `main` baut GitHub Actions zusätzlich das Paket und lädt es als Release `latest` hoch.

Lizenz: GPL-2.0-or-later. Das Protokollwissen stammt aus OpenRGB, g810-led und libratbag.
