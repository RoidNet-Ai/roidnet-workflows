# Claiming a file is not there

Written 2026-12-24, after the second sweep in one week reported a file absent
when the clone had simply never checked it out.

## The shape

A sparse or partial checkout holds only the paths it was told to hold. `ls`,
`find` and a bare `grep` read the working tree, so in a sparse clone they answer
"no such file" for a file that is in the commit. The answer is true about the
disk and false about the repo, and nothing in the output says which.

Twice this week that became a finding:

- eleven app repos were reported to have "no compositor and no data file at
  all". Fifteen of the sixteen hold their own script, faces and copy; the sweep
  had read a tree that had never checked out `store/`.
- bedtimestories' compositor was reported missing while the clone held only
  `lib/` and `pubspec.yaml`.

Both times the claim was written down as a measurement.

## The rule

An absence claim carries the read that produced it: the command, the path it
looked in, and what it found there.

    git -C <repo> ls-tree -r --name-only HEAD | grep -i 'store/\|\.py$'

`git ls-tree` reads the commit, not the disk, so it cannot be fooled by a
sparse checkout. `git cat-file -e HEAD:<path>` answers for one path. A claim
that does not show one of those is a guess wearing a measurement's clothes.

## The tell

A tree whose top level holds `lib/` and `pubspec.yaml` and nothing else is not a
small repo. It is a partial checkout, and every absence it reports is suspect
until `git ls-tree` says the same thing.

Related: a sparse clone also stages every path it never checked out as a
deletion, so a two-file change can commit the whole repo away. That is what
`store-sheet/checks/push_guard.py` refuses.

## The other half: a clone that has not fetched

Written 2026-12-24, the third false absence of the day. Same mistake, different
axis: the first two read a commit that was not on disk, this one read a branch
that was not in the clone.

migrainediary's clone sat on `main` at `900a61b` while `origin/main` was at
`f0134ba`, four commits further on - `fad557c`, `b4f35f7`, `c48644c`, `f0134ba`,
which between them are the whole designed store set. A `git log main` in that clone reads as if the store work never landed,
and it is as convincing as a real absence because it is the same command.

`git ls-tree` does not save you here: it answers about the commit you are
pointed at, and the commit is the stale part. Fetch first, then ask the remote's
branch, not your own:

    git -C <repo> fetch origin <branch>
    git -C <repo> merge-base --is-ancestor <sha> origin/<branch>   # exit 0 = it is there
    git -C <repo> ls-remote <url> refs/heads/<branch>              # what the remote holds now

Before a commit is reported missing, or a repo reported to be behind, the read
that produced it names `origin/<branch>` and the sha the remote is at. A claim
about `main` that only ever looked at a local `main` is a claim about this
clone's last fetch, not about the repo.
