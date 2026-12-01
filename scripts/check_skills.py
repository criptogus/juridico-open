"""Valida o frontmatter das skills sem certificar conteúdo jurídico."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
MIN_BODY_CHARS = 100


def load_skill(path: Path) -> dict:
    parts = path.read_text(encoding="utf-8").split("---", 2)
    assert len(parts) == 3, f"Frontmatter ausente: {path}"
    meta = yaml.safe_load(parts[1])
    assert isinstance(meta, dict), path
    assert meta["name"] == path.parent.name, path
    assert isinstance(meta.get("description"), str) and meta["description"], path
    body = parts[2].strip()
    assert len(body) > MIN_BODY_CHARS, f"Corpo curto demais: {path}"
    return {"name": meta["name"], "description": meta["description"], "body": body}


def main() -> int:
    files = sorted((ROOT / "skills").glob("*/SKILL.md"))
    assert files, "Nenhuma skill encontrada"
    skills = [load_skill(path) for path in files]
    names = [skill["name"] for skill in skills]
    assert len(names) == len(set(names)), f"Nomes duplicados: {names}"
    print(
        f"{len(files)} skills: frontmatter válido "
        "(não é certificação jurídica nem comportamental)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
