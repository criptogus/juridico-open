"""Testa o passo que abre o PR de sincronização, inclusive o push real."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
NEW_SHA = "a" * 40
BRANCH = f"automation/upstream-{NEW_SHA}"


def workflow_script() -> str:
    path = Path(
        os.environ.get("WORKFLOW_UNDER_TEST", ROOT / ".github/workflows/sync-upstream.yml")
    )
    steps = yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"]["update"]["steps"]
    return next(step["run"] for step in steps if step.get("name") == "Open update PR")


class RepoFixture:
    """Repositório local com remoto bare, sem tocar na rede."""

    def __init__(self, root: Path):
        self.root = root
        self.remote = root / "remote.git"
        self.work = root / "work"
        self.log = root / "gh.log"
        env = {
            "GIT_CONFIG_GLOBAL": str(root / "gitconfig"),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Test",
            "GIT_AUTHOR_EMAIL": "test@example.org",
            "GIT_COMMITTER_NAME": "Test",
            "GIT_COMMITTER_EMAIL": "test@example.org",
        }
        self.env = dict(os.environ, **env)
        Path(self.env["GIT_CONFIG_GLOBAL"]).write_text("")

    def git(self, *args, cwd=None):
        return subprocess.check_output(
            ["git", *args],
            cwd=cwd or self.work,
            env=self.env,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()

    def create(self):
        (self.root / "bin").mkdir()
        gh = self.root / "bin" / "gh"
        gh.write_text(
            "#!/bin/sh\n"
            'echo "$*" >> "$GH_LOG"\n'
            'if [ "$2" = list ]; then echo "$PR_COUNT"; fi\n'
        )
        gh.chmod(0o755)
        self.git("init", "--bare", "-b", "main", str(self.remote), cwd=self.root)
        self.work.mkdir()
        self.git("init", "-b", "main")
        (self.work / "file.txt").write_text("inicial\n")
        self.git("add", "file.txt")
        self.git("commit", "-m", "inicial")
        self.git("remote", "add", "origin", str(self.remote))
        self.git("push", "-u", "origin", "main")
        (self.work / ".cache").mkdir()
        (self.work / ".cache" / "sync-report.json").write_text(f'{{"new_sha":"{NEW_SHA}"}}')
        (self.work / "file.txt").write_text("alterado\n")
        self.git("add", "file.txt")

    def run(self, pr_count: str) -> None:
        env = dict(
            self.env,
            PATH=str(self.root / "bin") + os.pathsep + os.environ["PATH"],
            GH_LOG=str(self.log),
            PR_COUNT=pr_count,
        )
        subprocess.run(
            ["bash", "-e", "-c", workflow_script()],
            cwd=self.work,
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )


class WorkflowTests(unittest.TestCase):
    def test_push_reaches_remote_and_opens_pr(self):
        with tempfile.TemporaryDirectory() as td:
            repo = RepoFixture(Path(td))
            repo.create()
            repo.run("0")
            self.assertEqual(
                repo.git("show", f"{BRANCH}:file.txt", cwd=repo.remote), "alterado"
            )
            self.assertIn(
                "synchronize upstream",
                repo.git("log", "-1", "--format=%s", BRANCH, cwd=repo.remote),
            )
            self.assertIn("pr create", repo.log.read_text())

    def test_existing_branch_does_not_duplicate_push(self):
        with tempfile.TemporaryDirectory() as td:
            repo = RepoFixture(Path(td))
            repo.create()
            repo.run("0")
            before = repo.git("rev-parse", BRANCH, cwd=repo.remote)
            repo.run("1")
            self.assertEqual(repo.git("rev-parse", BRANCH, cwd=repo.remote), before)
            self.assertEqual(repo.log.read_text().count("pr create"), 1)

    def test_recovered_pr_does_not_create_a_second_one(self):
        with tempfile.TemporaryDirectory() as td:
            repo = RepoFixture(Path(td))
            repo.create()
            repo.git("push", "origin", f"HEAD:{BRANCH}")
            repo.run("1")
            self.assertNotIn("pr create", repo.log.read_text())

    def test_missing_upstream_pr_is_recovered(self):
        with tempfile.TemporaryDirectory() as td:
            repo = RepoFixture(Path(td))
            repo.create()
            repo.git("push", "origin", f"HEAD:{BRANCH}")
            repo.run("0")
            self.assertIn("pr create", repo.log.read_text())


if __name__ == "__main__":
    unittest.main()
