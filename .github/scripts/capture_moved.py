"""Refuse a capture pass that did not move between shots.

Three repos in one night shipped a set where two or three slots were the same picture: the
driver tapped, waited for something, and shot without ever checking that the screen had
changed. walkingplan's en-US raw 01, 08 and 09 are one picture across three slots, which is
not three spare slots and not three screens - it is a pass that produced nothing, wearing a
log that says it produced nine frames.

So the frame is refused by name at the moment it is produced, before the compositor can turn
it into shipping art. The threshold is the frame check's own (checks/check_frames.py), so the
capture lane and the check lane cannot disagree about what "the same picture" means, and a
pair that is genuinely two states is named in store/frame_exemptions.txt like any other.

Usage: capture_moved.py DIR [DIR...]
Exit 0 when every consecutive pair in a directory differs, 1 when one does not.
"""

import os
import sys

from PIL import Image

SIG_PIXEL = 24
SIG_SIZE = (160, 200)
NEAR_DUP_SHARE = 2.0
EXEMPTIONS = 'store/frame_exemptions.txt'


def signature(path):
    img = Image.open(path).convert('RGB').resize(SIG_SIZE, Image.BOX)
    return img.tobytes()


def share_differing(a, b):
    n = 0
    for i in range(0, len(a), 3):
        if (abs(a[i] - b[i]) > SIG_PIXEL or abs(a[i + 1] - b[i + 1]) > SIG_PIXEL
                or abs(a[i + 2] - b[i + 2]) > SIG_PIXEL):
            n += 1
    return 100.0 * n / (len(a) / 3)


def load_exemptions(start):
    d = os.path.abspath(start)
    for _ in range(5):
        path = os.path.join(d, EXEMPTIONS)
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
                    sig = signature(f)
                except Exception as exc:
                    print('UNREADABLE %s: %s' % (f, exc))
                    failures += 1
                    continue
                for prev_name, prev_sig in seen:
                    share = share_differing(prev_sig, sig)
                    if share > NEAR_DUP_SHARE:
                        continue
                    pair = (os.path.basename(prev_name), os.path.basename(f))
                    if pair in exempt or pair[::-1] in exempt:
                        print('EXEMPT %s and %s - the capture did not move, and the pair is '
                            'named in %s' % (prev_name, f, EXEMPTIONS))
                    else:
                        failures += 1
                        print('STALLED %s and %s are the same picture twice (%.2f%% of the '
                            'screen area differs) - the capture did not move between these '
                            'two shots, so the screen the later one owes was never '
                            'photographed' % (prev_name, f, share))
                seen.append((f, sig))
        print('%s: %d frame(s) compared' % (d, len(files)))
    if failures:
        print('::error::the capture did not move between %d pair(s) of shots; re-shoot rather '
              'than dropping the slot, and name a pair that is genuinely two states in %s'
              % (failures, EXEMPTIONS))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
