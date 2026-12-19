pkgname=nameof
pkgver=0.1.0
pkgrel=1
pkgdesc="Encuentra el paquete de Arch (pacman/AUR) por nombre, descripción o nombre de apt"
arch=('any')
license=('MIT')
depends=('python' 'pacman')
optdepends=('fzf: selector interactivo' 'yay: instalar desde el AUR' 'paru: instalar desde el AUR')
source=()

package() {
  install -Dm755 "$startdir/nameof" "$pkgdir/usr/bin/nameof"
  install -Dm644 "$startdir/data/apt_map.json" "$pkgdir/usr/share/nameof/apt_map.json"
  install -Dm644 "$startdir/data/apt_generated.json" "$pkgdir/usr/share/nameof/apt_generated.json"
}
