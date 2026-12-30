"""Mantiene las copias propias (matagar/nixdesk-dep-*) de los repos que usa la compilación.

Uso, desde la raíz del repo y después de fusionar una versión nueva de RustDesk:
    python .github/scripts/nixdesk-dependencias.py            reescribe .cargo/config.toml
    python .github/scripts/nixdesk-dependencias.py --copiar   además crea los forks y las
        etiquetas que falten (usa `gh` con la sesión iniciada)

Cargo.lock conserva las direcciones originales: el reemplazo de origen de Cargo las
lleva a las copias, en el mismo commit. No cubre flutter/pubspec.*, .gitmodules ni los
flujos, que tienen la dirección escrita. hwcodec va aparte: su copia tiene un commit
propio (rama `nixdesk`) porque su submódulo `externals` también es de rustdesk-org.
"""
import pathlib
import re
import subprocess
import sys

CUENTA = "matagar"
INICIO = "# >>> copias propias (generado por .github/scripts/nixdesk-dependencias.py)"
FIN = "# <<< copias propias"


def nombre(repo):
    base = repo.split("/")[-1].removesuffix(".git").lower().replace("_", "-")
    return f"nixdesk-dep-{base}"


def dependencias():
    lock = pathlib.Path("Cargo.lock").read_text(encoding="utf-8")
    hallados = set(re.findall(
        r'"git\+https://github\.com/([^?#"]+)(?:\?(branch|rev|tag)=([^#"]+))?#([0-9a-f]{40})"', lock))
    return sorted(d for d in hallados if not d[0].startswith(CUENTA + "/"))


def gh(*args):
    r = subprocess.run(["gh", "api", *args], capture_output=True, text=True)
    return r.returncode == 0, (r.stdout or r.stderr).strip()


def copiar(repo, sha):
    repo = repo.removesuffix(".git")
    copia = f"{CUENTA}/{nombre(repo)}"
    if not gh(f"repos/{copia}")[0]:
        bien, salida = gh("-X", "POST", f"repos/{repo}/forks", "-f", f"name={nombre(repo)}")
        if not bien:
            sys.exit(f"No se pudo copiar {repo}: {salida}")
    etiqueta = f"nixdesk-{sha[:12]}"
    if not gh(f"repos/{copia}/git/ref/tags/{etiqueta}")[0]:
        bien, salida = gh("-X", "POST", f"repos/{copia}/git/refs",
                          "-f", f"ref=refs/tags/{etiqueta}", "-f", f"sha={sha}")
        if not bien:
            sys.exit(f"{copia} no tiene el commit {sha} (si es reciente, reintentar): {salida}")
    print("bien", copia, sha[:12])


def main():
    deps = dependencias()
    if "--copiar" in sys.argv:
        for repo, _, _, sha in deps:
            copiar(repo, sha)
    lineas = [INICIO]
    for repo, tipo, valor, sha in deps:
        n = nombre(repo)
        lineas += [f'[source."{n}-original"]', f'git = "https://github.com/{repo}"']
        if tipo:
            lineas.append(f'{tipo} = "{valor}"')
        lineas += [f'replace-with = "{n}"', f'[source."{n}"]',
                   f'git = "https://github.com/{CUENTA}/{n}"', f'rev = "{sha}"']
    lineas.append(FIN)
    ruta = pathlib.Path(".cargo/config.toml")
    texto = ruta.read_text(encoding="utf-8")
    texto = re.sub(re.escape(INICIO) + r".*?" + re.escape(FIN) + r"\n?", "", texto, flags=re.S)
    ruta.write_text(texto.rstrip("\n") + "\n\n" + "\n".join(lineas) + "\n",
                    encoding="utf-8", newline="\n")
    print(len(deps), "reemplazos en", ruta)


if __name__ == "__main__":
    main()
