import argparse
import json
import shutil
import sqlite3
import subprocess
import sys
import sysconfig
from pathlib import Path

from . import __version__
from .core import (
    build_index,
    get_article,
    index_info,
    search,
    verify_reference,
    verify_references,
)

PROGRESS_EVERY = 200


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(root), *args], text=True, stderr=subprocess.DEVNULL
    ).strip()


def revision(root: Path) -> str:
    top = git(root, "rev-parse", "--show-toplevel")
    if Path(top).resolve() != root.resolve():
        raise ValueError("Corpus must be a Git checkout root")
    if git(root, "status", "--porcelain"):
        raise ValueError("Corpus checkout is dirty")
    return git(root, "rev-parse", "HEAD")


def git_entries(root: Path):
    """Stream (path, blob) from the Git index; skip-worktree entries do not exist locally."""
    proc = subprocess.Popen(
        ["git", "-C", str(root), "ls-files", "-s", "-t", "-z"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    assert proc.stdout is not None
    buffer = b""
    try:
        while True:
            chunk = proc.stdout.read(1 << 16)
            if not chunk:
                break
            buffer += chunk
            while b"\0" in buffer:
                entry, buffer = buffer.split(b"\0", 1)
                if not entry:
                    continue
                header, _, path = entry.partition(b"\t")
                tag, mode, blob, stage = header.split()
                if tag == b"S" or stage != b"0" or mode == b"160000":
                    continue
                yield path.decode("utf-8"), blob.decode("ascii")
    finally:
        try:
            proc.stdout.close()
        except OSError:
            pass
        code = proc.wait()
        if code not in (0, -13):
            raise subprocess.CalledProcessError(code, proc.args)


def _manifest_for(root: Path, paths) -> dict:
    wanted = set(paths)
    return {path: blob for path, blob in git_entries(root) if path in wanted}


def _progress(done: int, path: str | None = None) -> None:
    if done % PROGRESS_EVERY == 0:
        print(f"\r{done} documentos indexados", end="", file=sys.stderr, flush=True)


def _load_references(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = [json.loads(line) for line in text.splitlines() if line.strip()]
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        raise ValueError("Referências devem ser um objeto, uma lista ou JSONL")
    return data


def _skills_root(checkout_root: Path | None = None) -> Path:
    """Prefer the development tree; otherwise use the installed data directory."""
    checkout = (checkout_root or Path(__file__).resolve().parents[2]) / "skills"
    if checkout.is_dir():
        return checkout
    installed = Path(sysconfig.get_path("data")) / "share" / "juridico-open" / "skills"
    if installed.is_dir():
        return installed
    raise ValueError("Skills não encontradas nesta instalação")


def _list_skills(root: Path) -> list[dict]:
    import yaml

    skills = []
    for path in sorted(root.glob("*/SKILL.md")):
        parts = path.read_text(encoding="utf-8").split("---", 2)
        metadata = yaml.safe_load(parts[1]) if len(parts) == 3 else {}
        skills.append(
            {
                "name": (metadata or {}).get("name", path.parent.name),
                "description": (metadata or {}).get("description"),
                "path": str(path.parent),
            }
        )
    return skills


def _add_index_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--allow-audit",
        action="store_true",
        help="inclui candidatos/, snapshots/, backup/ e auditorias/",
    )
    parser.add_argument("--max-file-bytes", type=int, default=None)
    parser.add_argument("--progress", action="store_true")


def _add_search_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--query", required=True)
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--tipo")
    parser.add_argument("--uf")
    parser.add_argument("--ano")
    parser.add_argument("--versao", help="filtra versao_texto, ex.: original ou compilada")
    parser.add_argument(
        "--excluir-revogadas",
        action="store_true",
        help="exclui apenas normas marcadas como revogadas na fonte",
    )
    parser.add_argument("--jsonl", action="store_true")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Busca jurídica com proveniência; não certifica vigência."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    index_parser = sub.add_parser("index", help="constrói o índice local")
    _add_index_arguments(index_parser)

    search_parser = sub.add_parser("search", help="busca dispositivos com proveniência")
    _add_search_arguments(search_parser)

    article_parser = sub.add_parser("article", help="consulta um artigo pelo número")
    article_parser.add_argument("--index", type=Path, required=True)
    article_parser.add_argument("--path", required=True)
    article_parser.add_argument("--number", required=True)

    info_parser = sub.add_parser("info", help="mostra metadados do índice")
    info_parser.add_argument("--index", type=Path, required=True)

    verify_parser = sub.add_parser("verify", help="verifica integridade de referências")
    verify_parser.add_argument("--corpus", type=Path, required=True)
    group = verify_parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--reference", type=Path)
    group.add_argument("--references", type=Path)

    skills_parser = sub.add_parser("skills", help="lista ou copia as skills instaladas")
    skills_parser.add_argument("--copy", type=Path, metavar="DIR")

    return parser


def command_index(args) -> int:
    callback = _progress if args.progress else None
    result = build_index(
        args.corpus,
        args.output,
        revision(args.corpus),
        entries=git_entries(args.corpus),
        progress=callback,
        allow_audit=args.allow_audit,
        max_file_bytes=args.max_file_bytes,
    )
    if args.progress:
        print(f"\r{result['documents']} documentos indexados", file=sys.stderr)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def command_search(args) -> int:
    filters = {
        "tipo": args.tipo,
        "uf": args.uf,
        "ano": args.ano,
        "versao": args.versao,
        "excluir_revogadas": args.excluir_revogadas,
    }
    results = search(args.index, args.query, args.limit, args.offset, filters)
    if args.jsonl:
        for item in results:
            print(json.dumps(item, ensure_ascii=False, default=str))
    else:
        print(json.dumps(results, ensure_ascii=False, default=str, indent=2))
    return 0


def command_info(args) -> int:
    print(json.dumps(index_info(args.index), ensure_ascii=False, indent=2))
    return 0


def command_verify(args) -> int:
    current = revision(args.corpus)
    if args.reference is not None:
        reference = json.loads(args.reference.read_text(encoding="utf-8"))
        if not isinstance(reference, dict) or not all(
            isinstance(reference.get(key), str) for key in ("path", "commit", "sha256")
        ):
            raise ValueError(
                "Reference must be an object with path, commit and sha256 strings"
            )
        manifest = _manifest_for(args.corpus, [reference["path"]])
        verified = verify_reference(args.corpus, reference, current, manifest)
        print(json.dumps({"verified": verified}))
        return 0 if verified else 1

    references = _load_references(args.references)
    wanted = {ref.get("path") for ref in references if isinstance(ref, dict)}
    manifest = _manifest_for(args.corpus, wanted)
    result = verify_references(args.corpus, references, current, manifest)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["verified"] else 1


def command_skills(args) -> int:
    root = _skills_root()
    skills = _list_skills(root)
    if args.copy is None:
        print(json.dumps(skills, ensure_ascii=False, indent=2))
        return 0
    args.copy.mkdir(parents=True, exist_ok=True)
    for skill in skills:
        shutil.copytree(skill["path"], args.copy / skill["name"], dirs_exist_ok=True)
    print(json.dumps({"copied": len(skills), "destination": str(args.copy)}, indent=2))
    return 0


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        if args.command == "index":
            return command_index(args)
        if args.command == "search":
            return command_search(args)
        if args.command == "article":
            print(
                json.dumps(
                    get_article(args.index, args.path, args.number),
                    ensure_ascii=False,
                    default=str,
                    indent=2,
                )
            )
            return 0
        if args.command == "info":
            return command_info(args)
        if args.command == "verify":
            return command_verify(args)
        return command_skills(args)
    except (OSError, ValueError, KeyError, sqlite3.Error, subprocess.CalledProcessError) as exc:
        parser.exit(2, f"Erro: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
