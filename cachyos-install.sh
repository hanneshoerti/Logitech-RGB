#!/bin/sh
# logi-rgb auf CachyOS / Arch installieren oder aktualisieren.
#
#   curl -fsSL https://raw.githubusercontent.com/hanneshoerti/Logitech-RGB/main/cachyos-install.sh | sh
#
# Anderes OpenRGB-Profil als "Hannes" uebernehmen:
#   curl -fsSL .../cachyos-install.sh | sh -s -- MeinProfil
set -e

REPO=hanneshoerti/Logitech-RGB
PKG=logi-rgb-latest-any.pkg.tar.zst
PROFILE=${1:-Hannes}
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

command -v pacman >/dev/null 2>&1 || { echo "Kein pacman gefunden - dieses Skript ist fuer CachyOS/Arch."; exit 1; }

echo ":: Lade logi-rgb ..."
if ! curl -fL --progress-bar -o "$TMP/$PKG" "https://github.com/$REPO/releases/download/latest/$PKG"; then
    # privates Repository: ueber die GitHub-CLI (gh auth login) laden
    if command -v gh >/dev/null 2>&1 && gh release download latest -R "$REPO" -p "$PKG" -D "$TMP" --clobber; then
        :
    else
        echo "Download fehlgeschlagen. Ist das Repository oeffentlich?"
        echo "Sonst einmal 'sudo pacman -S github-cli && gh auth login' ausfuehren und erneut starten."
        exit 1
    fi
fi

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
sudo pacman -U --noconfirm "$TMP/$PKG"

if cmp -s /etc/logi-rgb.conf /usr/share/logi-rgb/logi-rgb.conf \
   || grep -q "Importiert aus dem OpenRGB-Profil" /etc/logi-rgb.conf 2>/dev/null; then
    echo ":: Uebernehme OpenRGB-Profil '$PROFILE' ..."
    if ! sudo logi-rgb import "$PROFILE"; then
        echo
        echo "Das Profil '$PROFILE' gibt es auf diesem Rechner nicht."
        echo "Entweder die fertige Datei von einem anderen Rechner kopieren:"
        echo "    scp ANDERER-RECHNER:/etc/logi-rgb.conf /tmp/ && sudo cp /tmp/logi-rgb.conf /etc/"
        echo "    sudo logi-rgb apply"
        echo "oder ein anderes Profil waehlen:  logi-rgb import --list"
    fi
else
    echo ":: /etc/logi-rgb.conf ist schon eingerichtet und bleibt so."
    echo "   Neu aus OpenRGB uebernehmen:  sudo logi-rgb import $PROFILE"
    sudo logi-rgb apply || true
fi

echo
echo ":: Fertig. Das Profil wird ab jetzt bei jedem KVM-Umschalten automatisch gesetzt."
