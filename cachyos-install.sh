#!/bin/sh
# logi-rgb auf CachyOS / Arch installieren oder aktualisieren.
#
#   curl -fsSL https://raw.githubusercontent.com/hanneshoerti/Logitech-RGB/main/cachyos-install.sh | sh
#
# Das Profil "Hannes" ist eingebaut. Statt dessen ein OpenRGB-Profil von
# diesem Rechner uebernehmen:
#   curl -fsSL .../cachyos-install.sh | sh -s -- MeinProfil
set -e

REPO=hanneshoerti/Logitech-RGB
PROFILE=$1
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

command -v pacman >/dev/null 2>&1 || { echo "Kein pacman gefunden - dieses Skript ist fuer CachyOS/Arch."; exit 1; }

[ "$(id -u)" -ne 0 ] || { echo "Bitte als normaler Benutzer starten (ohne sudo) - sudo wird bei Bedarf abgefragt."; exit 1; }

# Benoetigte Werkzeuge (makepkg braucht fakeroot)
for tool in fakeroot python; do
    command -v "$tool" >/dev/null 2>&1 || NEED="$NEED $tool"
done
if [ -n "$NEED" ]; then
    echo ":: Installiere:$NEED"
    sudo pacman -S --needed --noconfirm $NEED
fi

echo ":: Lade logi-rgb ..."
curl -fL --progress-bar -o "$TMP/src.tar.gz" "https://github.com/$REPO/archive/refs/heads/main.tar.gz"
mkdir "$TMP/src"
tar xzf "$TMP/src.tar.gz" -C "$TMP/src" --strip-components=1

echo ":: Baue Paket ..."
(cd "$TMP/src" && PKGDEST="$TMP/out" PKGEXT=.pkg.tar.zst makepkg --noconfirm --cleanbuild --nocheck >/dev/null)
PKGFILE=$(ls "$TMP"/out/logi-rgb-*-any.pkg.tar.zst | head -n1)

# Reste einer frueheren Installation per install.sh entfernen
if [ -e /usr/local/bin/logi-rgb ] || [ -e /etc/systemd/system/logi-rgb@.service ]; then
    echo ":: Entferne alte Installation aus /usr/local ..."
    sudo systemctl disable logi-rgb-resume.service >/dev/null 2>&1 || true
    sudo rm -f /usr/local/bin/logi-rgb /etc/udev/rules.d/70-logi-rgb.rules \
               /etc/systemd/system/logi-rgb@.service /etc/systemd/system/logi-rgb-resume.service
    sudo rm -rf /usr/local/share/logi-rgb
fi
# Eine nicht vom Paket stammende Konfiguration wuerde pacman blockieren
if ! pacman -Qq logi-rgb >/dev/null 2>&1 && [ -e /etc/logi-rgb.conf ]; then
    sudo mv /etc/logi-rgb.conf /etc/logi-rgb.conf.alt
    echo ":: Alte Konfiguration gesichert: /etc/logi-rgb.conf.alt"
fi

echo ":: Installiere Paket ..."
sudo pacman -U --noconfirm "$PKGFILE"

# Fruehere Vorlagen/Importe durch das eingebaute Profil ersetzen
if grep -q "logi-rgb-standardkonfiguration\|dein Standardprofil fuer G810 und G502\|Importiert aus dem OpenRGB-Profil" /etc/logi-rgb.conf 2>/dev/null; then
    sudo cp /etc/logi-rgb.conf /etc/logi-rgb.conf.alt
    sudo cp /usr/share/logi-rgb/logi-rgb.conf /etc/logi-rgb.conf
fi
sudo rm -f /etc/logi-rgb.conf.pacnew

if [ -n "$PROFILE" ]; then
    echo ":: Uebernehme OpenRGB-Profil '$PROFILE' ..."
    sudo logi-rgb import "$PROFILE" || echo "Profil '$PROFILE' nicht gefunden - eingebautes Profil bleibt aktiv."
else
    echo ":: Setze Profil Hannes ..."
    sudo logi-rgb apply || true
fi

echo
echo ":: Fertig. Das Profil wird ab jetzt bei jedem KVM-Umschalten automatisch gesetzt."
