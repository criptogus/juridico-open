"""Legislação brasileira rastreável com referências verificáveis.

A biblioteca não certifica vigência nem substitui revisão jurídica. Toda
referência aponta para commit, caminho e SHA-256 da cópia consultada.
"""

__version__ = "0.3.0"

from .articles import extract_articles, extract_chunks, normalize_number  # noqa: E402
from .core import (  # noqa: E402
    build_index,
    candidate_norm,
    get_article,
    index_info,
    read_document,
    search,
    verify_reference,
    verify_references,
)

__all__ = [
    "build_index",
    "candidate_norm",
    "extract_articles",
    "extract_chunks",
    "get_article",
    "index_info",
    "normalize_number",
    "read_document",
    "search",
    "verify_reference",
    "verify_references",
    "__version__",
]
