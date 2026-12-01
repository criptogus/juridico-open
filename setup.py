"""Metadados estáticos; as skills são anexadas como arquivos de dados."""

import runpy
from pathlib import Path

from setuptools import setup

manifest = runpy.run_path(str(Path(__file__).parent / "scripts" / "skills_manifest.py"))
setup(data_files=manifest["skills_data_files"]())
