"""Mapeia skills fora de ``src/`` para o diretório de dados da instalação.

As skills ficam na raiz para serem navegáveis no GitHub, mas a CLI as procura em
``share/juridico-open/skills/<nome>/SKILL.md`` (ver ``cli._skills_root``).
"""

from pathlib import Path

PREFIX = "share/juridico-open/skills"


def skills_data_files(root: Path | str = "skills") -> list[tuple[str, list[str]]]:
    root = Path(root)
    return [
        (f"{PREFIX}/{path.parent.name}", [path.as_posix()])
        for path in sorted(root.glob("*/SKILL.md"))
    ]
