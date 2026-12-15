"""Command-line interface for branch-sweep."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


class GitError(Exception):
    """Raised when a Git command cannot be completed."""


def _git(args: list[str], cwd: Path, *, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if check and result.returncode:
        message = result.stderr.strip() or result.stdout.strip()
        raise GitError(message or f"git {' '.join(args)} failed")
    return result


def _resolve_base(cwd: Path, requested: str | None) -> tuple[str, str]:
    if requested:
        ref = requested
    else:
        remote_head = _git(
            ["symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD"],
            cwd,
            check=False,
        )
        if remote_head.returncode == 0:
            ref = remote_head.stdout.strip()
        else:
            ref = ""
            for candidate in ("main", "master", "trunk"):
                exists = _git(["rev-parse", "--verify", f"refs/heads/{candidate}"], cwd, check=False)
                if exists.returncode == 0:
                    ref = candidate
                    break
            if not ref:
                current = _git(["symbolic-ref", "--quiet", "--short", "HEAD"], cwd, check=False)
                if current.returncode:
                    raise GitError("Cannot detect a base branch in a detached HEAD; pass --base.")
                ref = current.stdout.strip()

    resolved = _git(["rev-parse", "--verify", f"{ref}^{{commit}}"], cwd, check=False)
    if resolved.returncode:
        raise GitError(f"Base ref {ref!r} does not resolve to a commit.")
    return ref, resolved.stdout.strip()


def _checked_out_branches(cwd: Path) -> set[str]:
    listing = _git(["worktree", "list", "--porcelain"], cwd)
    branches = set()
    for line in listing.stdout.splitlines():
        if line.startswith("branch refs/heads/"):
            branches.add(line.removeprefix("branch refs/heads/"))
    return branches


def find_merged_branches(cwd: Path, base: str | None = None) -> tuple[str, list[str]]:
    """Return the resolved base name and merged local branches safe to remove."""
    cwd = cwd.resolve()
    root = _git(["rev-parse", "--show-toplevel"], cwd).stdout.strip()
    repo = Path(root)
    base_ref, base_commit = _resolve_base(repo, base)

    protected = {base_ref}
    if base_ref.startswith("refs/heads/"):
        protected.add(base_ref.removeprefix("refs/heads/"))
    if base_ref.startswith("origin/"):
        protected.add(base_ref.removeprefix("origin/"))

    current = _git(["symbolic-ref", "--quiet", "--short", "HEAD"], repo, check=False)
    if current.returncode == 0:
        protected.add(current.stdout.strip())
    protected.update(_checked_out_branches(repo))

    refs = _git(
        ["for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads"],
        repo,
    )
    candidates = []
    for line in refs.stdout.splitlines():
        branch, commit = line.split(maxsplit=1)
        if branch in protected:
            continue
        merged = _git(
            ["merge-base", "--is-ancestor", commit, base_commit],
            repo,
            check=False,
        )
        if merged.returncode == 0:
            candidates.append(branch)
        elif merged.returncode != 1:
            raise GitError(merged.stderr.strip() or f"Could not inspect branch {branch!r}.")
    return base_ref, candidates


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="branch-sweep",
        description="Find local branches already merged into a base branch.",
    )
    parser.add_argument(
        "--base",
        metavar="REF",
        help="branch or commit to compare against (auto-detected by default)",
    )
    parser.add_argument(
        "--delete",
        action="store_true",
        help="delete the listed branches after asking for confirmation",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        base_ref, branches = find_merged_branches(Path.cwd(), args.base)
        if not branches:
            print(f"No merged local branches to sweep (base: {base_ref}).")
            return 0

        print(f"Merged local branches (base: {base_ref}):")
        for branch in branches:
            print(f"  {branch}")

        if not args.delete:
            print("\nNothing deleted. Run with --delete to remove these branches.")
            return 0

        try:
            answer = input(f"\nDelete {len(branches)} branch(es)? [y/N] ").strip().lower()
        except EOFError:
            print("Cancelled; no branches were deleted.")
            return 0
        if answer not in {"y", "yes"}:
            print("Cancelled; no branches were deleted.")
            return 0

        for branch in branches:
            _git(["branch", "-d", "--", branch], Path.cwd())
            print(f"Deleted {branch}")
        return 0
    except (GitError, OSError) as exc:
        print(f"branch-sweep: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
