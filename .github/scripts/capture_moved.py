"""Refuse a capture pass that did not move between shots.

Three repos in one night shipped a set where two or three slots were the same picture: the
driver tapped, waited for something, and shot without ever checking that the screen had
changed. walkingplan's en-US raw 01, 08 and 09 are one picture across three slots, which is
not three spare slots and not three screens - it is a pass that produced nothing, wearing a
log that says it produced nine frames.

How the frames were produced decides what a repeat means, and the reader of this message needs to
know which case they are in. An emulator pass that repeats a frame failed to navigate or failed to
wait. A widget-test golden that repeats a frame is a parameter that did not change what was drawn -
it pumps the boundary it is handed, so there is no previous screen to photograph and no timing to
fail. smallbusinessdeductions' family slot is the second kind: the shot passes initialGroup 'gifts',
the widget reads and filters on it, and the frame is identical to slot 01 anyway. A re-shoot does
nothing for that one; the app or the shot's arguments are what needs fixing. Check the repo's capture
command before re-shooting.

So the frame is refused by name at the moment it is produced, before the compositor can turn
it into shipping art. The threshold is the frame check's own (checks/check_frames.py), so the
capture lane and the check lane cannot disagree about what "the same picture" means, and a
pair that is genuinely two states is named in store/frame_exemptions.txt like any other.

Usage: capture_moved.py DIR [DIR...]
Exit 0 when every consecutive pair in a directory differs, 1 when one does not.
"""

import os
import sys

# One definition of "the same picture", owned by the frame check and imported here. Two
# implementations drifted within an hour of this guard being written - it measured the whole
# frame, the check measured the screen box - and the two then named different pairs on the same
# tree. A number that depends on which tool asked is not a number.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                os.pardir, os.pardir, 'checks'))
from check_frames import (  # noqa: E402
    NEAR_DUP_SHARE, _same_bytes, frame_signature, share_differing)

# An exemption a repo cannot write is a rule it cannot answer: a fastlane set had
# no place to name a pair that is genuinely two states, so its only option was a
# red. Every layout the frames live in gets a file, and the first one found wins.
EXEMPTIONS = ('store/frame_exemptions.txt',
              'store/screenshots/frame_exemptions.txt',
              'fastlane/frame_exemptions.txt')


def load_exemptions(start):
    d = os.path.abspath(start)
    for _ in range(5):
        path = next((os.path.join(d, e) for e in EXEMPTIONS
                     if os.path.isfile(os.path.join(d, e))), os.path.join(d, EXEMPTIONS[0]))
        if os.path.isfile(path):
            out = []
            for line in open(path, encoding='utf-8'):
                line = line.rstrip('\n')
                if not line.strip() or line.lstrip().startswith('#'):
                    continue
                parts = line.split('\t')
                if len(parts) >= 3:
                    out.append((os.path.basename(parts[0]), os.path.basename(parts[1])))
            return out
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return []


def main(argv):
    dirs = [a for a in argv if not a.startswith('-')]
    if not dirs:
        sys.exit('usage: capture_moved.py DIR [DIR...]')
    failures = 0
    for d in dirs:
        if not os.path.isdir(d):
            continue
        exempt = load_exemptions(d)
        # One directory at a time. The same slot rendered at two sizes is one screen, not a
        # stall, and comparing across directories named sixteen pairs on walkingplan where
        # eight were ar-SA/designed-1179x2556/02 against ar-SA/designed/02. check_frames has
        # always grouped by directory for the same reason; this now matches it.
        by_dir = {}
        for r, _ds, ns in os.walk(d):
            for n in ns:
                if n.lower().endswith('.png'):
                    by_dir.setdefault(r, []).append(os.path.join(r, n))
        files = sorted(f for group in by_dir.values() for f in group)
        if len(files) < 2:
            print('%s: %d frame(s), nothing to compare' % (d, len(files)))
            continue
        # Every shot against every earlier shot, not just the one before it. Measured on
        # walkingplan's raw pass: slot 10 re-photographed slot 03's screen after the pass had
        # already moved on, so comparing only the previous shot caught 1 of the 6 duplicates
        # the frame check finds. Ten shots is at most 45 comparisons, and a stall is worth
        # more than the arithmetic.
        for dirname in sorted(by_dir):
            seen = []
            for f in sorted(by_dir[dirname]):
                try:
                    sig = frame_signature(f)
                except Exception as exc:
                    print('UNREADABLE %s: %s' % (f, exc))
                    failures += 1
                    continue
                if sig is None:
                    print('UNREADABLE %s: it will not open' % f)
                    failures += 1
                    continue
                sig, size = sig
                for prev_name, prev_sig, prev_size in seen:
                    if size != prev_size:
                        continue  # a different size is a different capture
                    share = share_differing(prev_sig, sig)
                    if share > NEAR_DUP_SHARE:
                        continue
                    pair = (os.path.basename(prev_name), os.path.basename(f))
                    stalled = _same_bytes(prev_name, f)
                    if stalled:
                        # Two identical files are one file. A STALLED pair cannot be exempted:
                        # no reading of a caption makes one file into two screens.
                        failures += 1
                        print('STALLED %s and %s are the same bytes (%.2f%% of the screen area '
                              'differs) - one file written twice, so the screen the later slot '
                              'owes was never photographed' % (prev_name, f, share))
                        continue
                    if pair in exempt or pair[::-1] in exempt:
                        print('EXEMPT %s and %s - SUSPECT, and the pair is named in %s'
                            % (prev_name, f, ', '.join(EXEMPTIONS)))
                    else:
                        failures += 1
                        print('SUSPECT %s and %s are near-identical (%.2f%% of the screen area '
                            'differs) - the capture may not have moved between these two '
                            'shots: either the screen the later one owes was never photographed, '
                            'or it is the same screen with different content, which is what the '
                            'caption test settles' % (prev_name, f, share))
                seen.append((f, sig, size))
        print('%s: %d frame(s) compared' % (d, len(files)))
    if failures:
        print('::error::the capture did not move between %d pair(s) of shots; re-shoot rather '
              'than dropping the slot, and name a pair that is genuinely two states in %s'
              % (failures, ', '.join(EXEMPTIONS)))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
