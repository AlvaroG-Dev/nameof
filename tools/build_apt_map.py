#!/usr/bin/env python3
"""Genera data/apt_generated.json: equivalencias paquete apt -> paquete Arch.

Fuentes reales:
  * Ubuntu (noble: main/universe/multiverse) y Debian (bookworm: main/contrib/non-free)
    -> índices Packages.xz (nombre binario + paquete fuente).
  * Arch core/extra/multilib (.db) y la lista de nombres del AUR (packages.gz).

Para cada paquete .deb se prueban nombres candidatos (sin sufijos -dev/-doc...,
python3-X -> python-X, libX-perl -> perl-X, nombre del paquete fuente...) y se
elige el primero que existe en los repos oficiales, o si no, en el AUR.

Uso: tools/build_apt_map.py [--cache DIR] [--out data/apt_generated.json]
"""
import argparse
import gzip
import importlib.machinery
import importlib.util
import io
import json
import lzma
import re
import sys
import tarfile
import urllib.request
from pathlib import Path

UA = {"User-Agent": "nameof-map-builder"}
UBUNTU = [f"https://archive.ubuntu.com/ubuntu/dists/noble/{c}/binary-amd64/Packages.xz"
          for c in ("main", "universe", "multiverse")]
DEBIAN = [f"https://deb.debian.org/debian/dists/bookworm/{c}/binary-amd64/Packages.xz"
          for c in ("main", "contrib", "non-free")]
ARCH = {r: f"https://geo.mirror.pkgbuild.com/{r}/os/x86_64/{r}.db"
        for r in ("core", "extra", "multilib")}
AUR = "https://aur.archlinux.org/packages.gz"

VCS = re.compile(r"-(git|svn|hg|bzr|cvs|nightly|dev|beta|alpha|rc|appimage|snapshot)$")

# Las heurísticas viven en el script principal para que generador y consulta en vivo coincidan.
_ld = importlib.machinery.SourceFileLoader("nameof", str(Path(__file__).resolve().parent.parent / "nameof"))
_spec = importlib.util.spec_from_loader("nameof", _ld)
nameof = importlib.util.module_from_spec(_spec)
_ld.exec_module(nameof)
candidates = nameof.deb_candidates


def fetch(url, cache):
    f = cache / re.sub(r"[^A-Za-z0-9._-]", "_", url)
    if not f.exists():
        print("descargando", url, file=sys.stderr)
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=120) as r:
            f.write_bytes(r.read())
    return f.read_bytes()


def parse_packages(raw):
    """Genera (paquete, fuente) de un Packages.xz."""
    for stanza in lzma.decompress(raw).decode("utf-8", "replace").split("\n\n"):
        name = src = None
        for line in stanza.split("\n"):
            if line.startswith("Package: "):
                name = line[9:].strip()
            elif line.startswith("Source: "):
                src = line[8:].split()[0].strip()
        if name:
            yield name, (src or name)


def arch_names(raw):
    """Nombres de paquete (y provides sin .so) de un .db de pacman."""
    names, provides = set(), {}
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:*") as tf:
        for m in tf.getmembers():
            if not m.name.endswith("/desc"):
                continue
            txt = tf.extractfile(m).read().decode("utf-8", "replace")
            fields = re.findall(r"%(\w+)%\n(.*?)\n\n", txt + "\n", re.S)
            d = {k: v.split("\n") for k, v in fields}
            name = d["NAME"][0]
            names.add(name)
            for p in d.get("PROVIDES", []):
                p = re.split(r"[=<>]", p)[0]
                if ".so" not in p and p != name:
                    provides.setdefault(p, name)
    return names, provides


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default=str(Path.home() / ".cache" / "nameof-build"))
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "data" / "apt_generated.json"))
    a = ap.parse_args()
    cache = Path(a.cache)
    cache.mkdir(parents=True, exist_ok=True)

    official, provides = set(), {}
    for url in ARCH.values():
        n, p = arch_names(fetch(url, cache))
        official |= n
        provides.update(p)
    aur = {l.strip() for l in gzip.decompress(fetch(AUR, cache)).decode().splitlines()
           if l and not l.startswith("#")}
    aur = {n for n in aur if not VCS.search(n)}
    print(f"arch: {len(official)} paquetes, aur: {len(aur)} (sin vcs)", file=sys.stderr)

    # avisa de entradas manuales cuyo destino ya no existe en Arch/AUR
    curated = json.loads((Path(a.out).parent / "apt_map.json").read_text(encoding="utf-8"))["apt"]
    for k, v in curated.items():
        for t in ([v] if isinstance(v, str) else v):
            if t not in official and t not in provides and t not in aur:
                print(f"AVISO: apt_map.json: {k} -> {t} no existe en Arch/AUR", file=sys.stderr)

    debs = {}
    for url in UBUNTU + DEBIAN:                     # Ubuntu primero: tiene prioridad
        for name, src in parse_packages(fetch(url, cache)):
            debs.setdefault(name, src)
    print(f"deb: {len(debs)} paquetes binarios", file=sys.stderr)

    table, stats = {}, {"repo": 0, "aur": 0, "same": 0, "none": 0}
    for b, src in sorted(debs.items()):
        if b.endswith(("-dbgsym", "-udeb")) or "-dbg" in b[-5:]:
            continue
        hit = None
        for c, strong in candidates(b, src):
            if c in official:
                hit = c
                break
            if c in provides:
                hit = provides[c]
                break
        if hit is None:
            for c, strong in candidates(b, src):
                if strong and c in aur:
                    hit = c
                    break
        if hit is None:
            stats["none"] += 1
        elif hit == b:
            stats["same"] += 1
        else:
            table[b] = hit
            stats["repo" if hit in official else "aur"] += 1
    print(stats, file=sys.stderr)

    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"apt": table}, ensure_ascii=False, separators=(",", ":"),
                              sort_keys=True), encoding="utf-8")
    print(f"escrito {out} ({len(table)} equivalencias, {out.stat().st_size // 1024} KiB)", file=sys.stderr)


if __name__ == "__main__":
    main()
