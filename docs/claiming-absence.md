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
