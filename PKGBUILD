# Maintainer: hanneshoerti
# Baut das Paket aus diesem Verzeichnis:  makepkg -si
pkgname=logi-rgb
pkgver=1.1.0
pkgrel=1
pkgdesc="Beleuchtungsprofil fuer Logitech G810 und G502 setzen - klein, ohne OpenRGB, KVM-tauglich"
arch=('any')
url="https://github.com/hanneshoerti/Logitech-RGB"
license=('GPL-2.0-or-later')
depends=('python' 'systemd')
backup=('etc/logi-rgb.conf')
options=('!strip' '!debug')
install=packaging/arch/logi-rgb.install
source=()
sha256sums=()

check() {
    cd "$startdir"
    python -B tests/test_logi_rgb.py
}

package() {
    cd "$startdir"
    install -Dm755 logi-rgb                "$pkgdir/usr/bin/logi-rgb"
    install -Dm644 logi-rgb.conf           "$pkgdir/etc/logi-rgb.conf"
    install -Dm644 logi-rgb.conf           "$pkgdir/usr/share/logi-rgb/logi-rgb.conf"
    install -Dm644 logi-rgb.conf           "$pkgdir/usr/share/doc/logi-rgb/logi-rgb.conf.example"
    install -Dm644 README.md               "$pkgdir/usr/share/doc/logi-rgb/README.md"
    install -Dm644 70-logi-rgb.rules       "$pkgdir/usr/lib/udev/rules.d/70-logi-rgb.rules"
    install -Dm644 logi-rgb@.service       "$pkgdir/usr/lib/systemd/system/logi-rgb@.service"
    install -Dm644 logi-rgb-resume.service "$pkgdir/usr/lib/systemd/system/logi-rgb-resume.service"
    # Standby-Dienst direkt aktiv (statt systemctl enable)
    for t in suspend hibernate hybrid-sleep suspend-then-hibernate; do
        install -dm755 "$pkgdir/usr/lib/systemd/system/$t.target.wants"
        ln -s ../logi-rgb-resume.service "$pkgdir/usr/lib/systemd/system/$t.target.wants/logi-rgb-resume.service"
    done
}
