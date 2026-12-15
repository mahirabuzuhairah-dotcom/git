from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from branch_sweep.cli import find_merged_branches


def git(cwd: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


class FindMergedBranchesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.repo = Path(self.tempdir.name)
        git(self.repo, "init", "-b", "main")
        git(self.repo, "config", "user.name", "Test User")
        git(self.repo, "config", "user.email", "test@example.com")
        (self.repo / "file.txt").write_text("start\n", encoding="utf-8")
        git(self.repo, "add", "file.txt")
        git(self.repo, "commit", "-m", "initial")

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def test_only_merged_branches_not_current_or_base_are_candidates(self) -> None:
        git(self.repo, "checkout", "-b", "finished")
        with (self.repo / "file.txt").open("a", encoding="utf-8") as file:
            file.write("finished\n")
        git(self.repo, "commit", "-am", "finish work")
        git(self.repo, "checkout", "main")
        git(self.repo, "merge", "--no-ff", "finished", "-m", "merge finished")

        git(self.repo, "checkout", "-b", "unfinished")
        (self.repo / "unfinished.txt").write_text("work in progress\n", encoding="utf-8")
        git(self.repo, "add", "unfinished.txt")
        git(self.repo, "commit", "-m", "unfinished work")
        git(self.repo, "checkout", "main")

        base, branches = find_merged_branches(self.repo)

        self.assertEqual(base, "main")
        self.assertEqual(branches, ["finished"])

    def test_protects_branch_checked_out_in_linked_worktree(self) -> None:
        git(self.repo, "checkout", "-b", "finished")
        git(self.repo, "checkout", "main")
        git(self.repo, "merge", "--no-ff", "finished", "-m", "merge finished")
        worktree = self.repo.parent / f"{self.repo.name}-linked-worktree"
        git(self.repo, "worktree", "add", str(worktree), "finished")
        try:
            _, branches = find_merged_branches(self.repo)
            self.assertEqual(branches, [])
        finally:
            git(self.repo, "worktree", "remove", str(worktree))

    def test_protects_explicit_base_ref_when_not_current(self) -> None:
        git(self.repo, "checkout", "-b", "other")

        base, branches = find_merged_branches(self.repo, "refs/heads/main")

        self.assertEqual(base, "refs/heads/main")
        self.assertEqual(branches, [])

    def test_delete_requires_confirmation(self) -> None:
        git(self.repo, "checkout", "-b", "finished")
        git(self.repo, "checkout", "main")
        git(self.repo, "merge", "--no-ff", "finished", "-m", "merge finished")
        environment = os.environ.copy()
        environment["PYTHONPATH"] = str(Path(__file__).parents[1] / "src")

        declined = subprocess.run(
            [sys.executable, "-m", "branch_sweep.cli", "--delete"],
            cwd=self.repo,
            env=environment,
            input="n\n",
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("Cancelled", declined.stdout)
        self.assertEqual(git(self.repo, "branch", "--list", "finished"), "finished")

        accepted = subprocess.run(
            [sys.executable, "-m", "branch_sweep.cli", "--delete"],
            cwd=self.repo,
            env=environment,
            input="y\n",
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("Deleted finished", accepted.stdout)
        self.assertEqual(git(self.repo, "branch", "--list", "finished"), "")


if __name__ == "__main__":
    unittest.main()
