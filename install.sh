#!/bin/sh
# logi-rgb ohne Paketmanager installieren (z. B. Ubuntu/Debian/Fedora).
# Auf CachyOS/Arch besser das Paket nehmen:  makepkg -si   (siehe README)
#
# logi-rgb installieren:      sudo ./install.sh
# logi-rgb entfernen:         sudo ./install.sh --uninstall
set -e

BIN=/usr/local/bin/logi-rgb
CONF=/etc/logi-rgb.conf
RULES=/etc/udev/rules.d/70-logi-rgb.rules
UNIT_DIR=/etc/systemd/system
SHARE=/usr/local/share/logi-rgb
HERE=$(cd "$(dirname "$0")" && pwd)

if [ "$(id -u)" -ne 0 ]; then
    echo "Bitte mit sudo ausfuehren: sudo $0 $*"
    exit 1
fi

if [ "$1" = "--uninstall" ]; then
    systemctl disable logi-rgb-resume.service 2>/dev/null || true
    rm -f "$BIN" "$RULES" "$UNIT_DIR/logi-rgb@.service" "$UNIT_DIR/logi-rgb-resume.service"
    rm -rf "$SHARE"
    systemctl daemon-reload
    udevadm control --reload-rules
    echo "logi-rgb entfernt. Die Konfiguration $CONF wurde behalten."
    exit 0
fi

command -v python3 >/dev/null 2>&1 || { echo "python3 fehlt - bitte zuerst installieren."; exit 1; }

install -m 0755 "$HERE/logi-rgb" "$BIN"
install -m 0644 "$HERE/70-logi-rgb.rules" "$RULES"
install -Dm 0644 "$HERE/logi-rgb.conf" "$SHARE/logi-rgb.conf"
install -Dm 0644 "$HERE/logi-rgb.conf.example" "$SHARE/logi-rgb.conf.example"
for unit in logi-rgb@.service logi-rgb-resume.service; do
    sed "s|/usr/bin/logi-rgb|$BIN|" "$HERE/$unit" > "$UNIT_DIR/$unit"
    chmod 0644 "$UNIT_DIR/$unit"
done

if [ -e "$CONF" ] && grep -q "dein Standardprofil fuer G810 und G502\|logi-rgb-standardkonfiguration" "$CONF"; then
    mv "$CONF" "$CONF.alt"
    install -m 0644 "$HERE/logi-rgb.conf" "$CONF"
    echo "Alte Vorlage ersetzt durch Profil Hannes (Sicherung: $CONF.alt)"
elif [ -e "$CONF" ]; then
    echo "Vorhandene $CONF bleibt unveraendert."
else
    install -m 0644 "$HERE/logi-rgb.conf" "$CONF"
    echo "Konfiguration angelegt: $CONF"
fi

systemctl daemon-reload
systemctl enable logi-rgb-resume.service >/dev/null 2>&1 || true
udevadm control --reload-rules

# OpenRGB wuerde sich mit logi-rgb um die Geraete streiten
for svc in openrgb.service openrgb-server.service; do
    if systemctl is-active --quiet "$svc" 2>/dev/null; then
        echo "WARNUNG: $svc laeuft und kann das Profil ueberschreiben."
        echo "         Abschalten mit: sudo systemctl disable --now $svc"
    fi
done
if pgrep -x openrgb >/dev/null 2>&1 || pgrep -x OpenRGB >/dev/null 2>&1; then
    echo "WARNUNG: OpenRGB laeuft gerade (evtl. Autostart). Bitte beenden und Autostart entfernen."
fi

echo
echo "Erkannte Geraete:"
"$BIN" list || true
echo
echo "Profil jetzt anwenden:"
"$BIN" apply || true
echo
echo "Fertig. Ab jetzt wird das Profil bei jedem Umschalten am KVM automatisch gesetzt."
