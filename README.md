# nameof

Escribe un nombre aproximado, una descripción o un paquete de apt/Ubuntu y
`nameof` te da el comando para instalarlo en Arch (pacman o helper AUR).

```
nameof build-essential        # -> sudo pacman -S base-devel   (equivalente apt)
nameof grabar pantalla        # busca por descripción (con sinónimos es/en)
nameof visual studio code     # -> yay -S visual-studio-code-bin
nameof --offline htop         # sin consultar el AUR
nameof --json neofetch        # salida para scripts
nameof --run firefox          # instala el primer resultado (pide confirmación)
```

Opciones: `-n N`, `--apt`, `--aur-only`, `--repo-only`, `--offline`, `--run`,
`--no-run`, `--json`, `--no-color`.

En un terminal interactivo muestra un selector (fzf si está instalado) y pide
confirmación `[s/N]` antes de ejecutar nada; para paquetes AUR puedes pulsar
`p` para ver el PKGBUILD. Sin TTY solo imprime.

## Instalación

```
makepkg -si          # usa el PKGBUILD incluido
# o simplemente:
ln -s "$PWD/nameof" ~/.local/bin/nameof
```

## Cómo traduce nombres de apt

Por orden de prioridad:

1. `~/.config/nameof/apt_map.json` (tuyo) y `data/apt_map.json` (curada a mano).
2. `data/apt_generated.json`: ~29 000 equivalencias generadas de los índices
   reales de Ubuntu 24.04 y Debian 12 (77 000 paquetes binarios) cruzados con
   los nombres de core/extra/multilib y del AUR.
3. Si el nombre no está en las tablas: heurísticas (`python3-x`→`python-x`,
   `libx-dev`→`x`, `qtbase5-dev`→`qt5-base`, `openjdk-N-jdk`→`jdkN-openjdk`,
   `texlive-*`…) comprobadas contra pacman y el AUR, y por último Repology
   (confirma con los binarios de Debian/Ubuntu; caché en `~/.cache/nameof`).
   `--offline` desactiva las consultas de red.

Puedes pasar varios nombres de apt a la vez: `nameof git curl vim`.

Regenerar la tabla (descarga los índices actuales, unos 35 MB):

```
python3 tools/build_apt_map.py
```

Avisa de las entradas de `apt_map.json` cuyo destino ya no existe en Arch.

## Ampliar equivalencias apt

Crea `~/.config/nameof/apt_map.json`:

```json
{"apt": {"mi-paquete-deb": "mi-paquete-arch"}, "synonyms": {"hoja": "sheet"}}
```

Tests: `python -m unittest discover tests`
