# branch-sweep

**Find merged Git branches and clean them up without guessing.**

Old local branches pile up after work is merged. `branch-sweep` shows which
branches have already been merged into your base branch. It is read-only by
default; deletion requires an explicit flag and confirmation.

## Install

Requires Python 3.10+ and Git.

```sh
python -m pip install .
```

## Use

```text
$ branch-sweep
Merged local branches (base: origin/main):
  fix-typo
  add-search

Nothing deleted. Run with --delete to remove these branches.
```

When no `origin/HEAD` is configured, the base is detected from local `main`,
`master`, or `trunk`, then the current branch. Choose a base explicitly when
needed:

```sh
branch-sweep --base develop
```

Delete the displayed branches only after reviewing the list:

```sh
branch-sweep --delete
```

The command asks for confirmation before deleting. Git's safe `-d` deletion
is used, never force deletion. The current branch, base branch, and branches
checked out in any linked worktree are excluded.

## Development

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
```

## License

MIT. See [LICENSE](LICENSE).
