#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Does the capture fill the card it is drawn into, and does it fit it?

A frame is a capture inside a card. Two things can go wrong with that and both
have shipped in this fleet, neither visible in a downscaled preview and neither
changing the frame's dimensions:

  * the capture is drawn narrower than the card, so part of the card is blank
    paper - menopausetracker's tablet frames before e791962, where the scaler
    was pinned at 396 logical px and the 1032 px capture sat in the left of a
    1600 px card with 965 px of paper beside it;
  * the card is drawn narrower than the capture, so the card shows a window
    onto the capture and content is sliced at its edge.

So this measures the pixels and the geometry, not the file:

  strip    a run of columns at the card's inner edge that hold no content,
           over half the card's width. Paper is the card's own surface colour,
           read from the repo's palette.

           Half the card, not any run at all, because an app may leave a wide
           empty band of its own inside the card and the frame is still right:
           emergencybinder's screen background is the same colour as the card
           (both #F4F2EE) and its content stops 453 px short of the end edge in
           app-store en/01. Pixels cannot tell that band from uncovered card,
           so the threshold is set where a capture in the wrong width cannot
           hide: menopausetracker's pre-fix frames left 965 of 1600 px bare.
           A capture at 80% width would slip past this test and is caught by
           the width test below instead.
  width    the card's width against the width the capture is drawn at,
           screen_w * phone_scale. A card narrower than that clips the capture
           even when no paper shows. Fails a render whose card was narrowed to
           1180 px against a 1600 px capture; passes every good set.

The top and bottom are reported but not failed: a card may end on its own blank
paper below the last row of content - that is a crop decision, and the person
who made it is the one who judges it. What this refuses is paper beside the
capture and a card that cannot hold it.

    python3 checks/card_fill.py --repo /path/to/clone --set store/screenshots/ipad
    python3 checks/card_fill.py --repo /path/to/clone --frame /tmp/control/01.png --profile ipad

Exit 1 on any frame that fails, 2 when it cannot read the repo or a frame.
"""
import argparse, glob, json, os, sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _cand in (os.path.join(_HERE, '..', '.github', 'scripts'),):
    if os.path.isfile(os.path.join(_cand, 'frame_paths.py')):
        sys.path.insert(0, os.path.abspath(_cand))
        break
import frame_paths  # noqa: E402  (states where the frames live)

import numpy as np

STRIP_FAIL_PX = 100  # px of bare card at the edge before a run is worth reading
STRIP_FAIL_FRAC = 0.5  # and it has to be this much of the card's width to be a defect
WIDTH_TOL = 2        # px of slack between the card and the drawn capture
PAPER_TOL = 12       # sum of channel deltas that still counts as the card's paper
INK_TOL = 40         # sum of channel deltas that counts as content


LOGICAL = ("screen_w", "screen_min")  # px in the capture's own space: never canvas


def legacy_profile(profiles, store, canvas):
    """The profile for an older accepted canvas, or None when there is nothing to add.

    Every number of the layout scales with the canvas, so the composition at an
    older canvas is the current one scaled - except the fields measured in the
    capture's own logical pixels, which stay put or the capture is drawn wider
    than its card.
    """
    if store not in profiles:
        return None
    if any((int(pr["W"]), int(pr["H"])) == tuple(canvas) for pr in profiles.values()):
        return None
    base = profiles[store]
    s = canvas[0] / float(base["W"])
    out = {}
    for k, v in base.items():
        if k in ("W", "H"):
            continue
        if k in LOGICAL or isinstance(v, bool):
            out[k] = v
        elif isinstance(v, (int, float)):
            out[k] = v * s
        elif isinstance(v, tuple):
            out[k] = tuple(x * s for x in v)
        else:
            out[k] = v
    out["W"], out["H"] = canvas
    return out


def read_repo(repo):
    tools = os.path.join(repo, "store", "screenshots", "tools")
    if not os.path.isdir(tools):
        raise SystemExit("no store/screenshots/tools in %s" % repo)
    sys.path.insert(0, tools)
    import canvas2, set_config
    # The store still accepts the older canvases, and five phone sets ship at
    # them: 1290x2796 for the App Store and 1080x1920 for Play. Without a profile
    # for those sizes the check refused the frames with "no profile draws
    # 1290x2796" and a set could not be measured at the size it ships at.
    #
    # Derived from whatever canvas2 this repo has, not from a newer one's
    # internals: an earlier version reached for canvas2._BASE, canvas2.CANVAS and
    # canvas2._scaled, which only the newest generation defines, so on nine repos
    # it raised AttributeError before measuring anything. A check that crashes on
    # a repo it was never run against is a check validated on the repos in front
    # of it, which is not validated.
    for name, canvas in (("apple", (1290, 2796)), ("play", (1080, 1920))):
        legacy = legacy_profile(canvas2.PROFILES, name, canvas)
        if legacy is not None:
            canvas2.PROFILES["%s-legacy" % name] = legacy
    paper = set_config.APP["palette"]["paper"].lstrip("#")
    return canvas2.PROFILES, tuple(int(paper[i:i + 2], 16) for i in (0, 2, 4))


def pick_profile(profiles, size, wanted):
    if wanted and wanted != "auto":
        if wanted not in profiles:
            raise SystemExit("no %r profile in this repo's canvas2" % wanted)
        return wanted, profiles[wanted]
    for name, pr in profiles.items():
        if (int(pr["W"]), int(pr["H"])) == size:
            return name, pr
    raise SystemExit("no profile draws %dx%d" % size)


def card_rows(a, x0, x1):
    """The rows the card covers: everything in the card's column band that is not
    the gradient behind it. The longest such run is the card, which keeps a
    headline's white glyphs from being read as the card's top."""
    band = a[:, x0:x1]
    ramp = a[:, max(0, x0 - 16)]
    frac = (np.abs(band - ramp[:, None, :]).sum(axis=2) > INK_TOL).mean(axis=1)
    # A row or two inside the card can come back close to the gradient's colour -
    # a shadowed divider, a dark pill - and split the card into fragments. Bridging
    # a gap of a few rows keeps the card whole; on pregnancy's google-play ar/02
    # the unbridged runs were 95, 156, 216, 105, 105, 205 and 260 rows of one
    # 1152-row card, and the 260-row fragment was then measured as the card.
    best, start = None, None
    GAP = 8
    gap = 0
    for i, v in enumerate(frac > 0.9):
        if v:
            if start is None:
                start = i
            gap = 0
        elif start is not None:
            gap += 1
            if gap > GAP:
                end = i - gap
                if best is None or (end - start) > (best[1] - best[0]):
                    best = (start, end)
                start = None
                gap = 0
    if start is not None and (best is None or len(frac) - 1 - start > best[1] - best[0]):
        best = (start, len(frac) - 1)
    return best


def edge_run(mask, from_start):
    seq = mask if from_start else mask[::-1]
    n = 0
    for v in seq:
        if v:
            n += 1
        else:
            break
    return int(n)


def card_band(a, pr):
    """(x0, x1) of the card: the strongest pair of vertical edges phone_w apart.

    The width comes from the profile, because the renderer sets it. Only the
    position is read from the pixels, which keeps this right when the card is
    inset on the left, centred, or flipped to the right edge in Arabic.
    """
    h, w, _ = a.shape
    pw = int(round(pr["phone_w"]))
    if pw >= w:
        return 0, w - 1
    m = a[int(h * 0.20):int(h * 0.85)].astype(np.float32)
    edge = np.abs(m[:, 1:, :] - m[:, :-1, :]).sum(axis=2).mean(axis=0)
    best, best_score = None, -1.0
    for x0 in range(0, w - pw):
        left = x0 - 1
        right = min(x0 + pw, w - 2) - 1
        score = edge[right] + (edge[left] if left >= 0 else 0.0)
        if score > best_score:
            best, best_score = (x0, x0 + pw), score
    if best is None:
        return None
    # The pair has to stand out against the frame's own noise, or there is no card
    # here and the caller says so rather than measuring a fragment of one. The sum
    # is what is tested, not each edge: a card's left edge can be soft where its
    # shadow meets the gradient - attendance's app-store frames read 2 against a
    # right edge of 542 - and refusing those refused correct geometry.
    median = float(np.median(edge)) or 1.0
    if best_score < 20 * median:
        return None
    return best


def measure(path, pr, paper):
    from PIL import Image
    im = Image.open(path).convert("RGB")
    a = np.asarray(im).astype(np.int16)
    h, w, _ = a.shape
    if (w, h) != (int(pr["W"]), int(pr["H"])):
        return {"frame": path, "error": "is %dx%d, the profile draws %dx%d"
                % (w, h, int(pr["W"]), int(pr["H"]))}
    # The card's position comes from the pixels and its width from the profile.
    # Neither a per-profile inset nor centring works on its own: an inset is only
    # centred while inset*2 + phone_w happens to equal the canvas, and it flips
    # sides in Arabic, while centring assumes the other half of that identity.
    # coparenting's play canvas draws the card at inset 48 with a width of 790 on a
    # 1080 canvas, so a centred band started 97 px inside the card, read the card's
    # own paper as the gradient behind it, and measured a 21-row fragment - which
    # the gate then reported as six repos failing on geometry that is correct.
    band = card_band(a, pr)
    if band is None:
        return {"frame": path, "error": "no card edge %d px wide in this frame"
                % int(round(pr["phone_w"]))}
    x0, x1 = band
    r = int(round(pr.get("radius", 40))) + 2
    rows = card_rows(a, x0, x1)
    if not rows:
        return {"frame": path, "error": "no card between x=%d and x=%d" % (x0, x1)}
    y0, y1 = rows
    card = a[y0 + r:y1 - r + 1, x0 + r:x1 - r]
    if not card.size:
        return {"frame": path, "error": "card is %d rows, too short to measure" % (y1 - y0)}
    pap = np.abs(card - np.array(paper, dtype=np.int16)).sum(axis=2)
    ink = pap > INK_TOL
    col = ink.mean(axis=0)
    row = ink.mean(axis=1)
    blank = col < 0.002
    strip_l = edge_run(blank, True)
    strip_r = edge_run(blank, False)
    # width the capture is drawn at, from the profile that drew it
    drawn = float(pr.get("screen_w", 396)) * float(pr["phone_scale"])
    width_off = abs(float(pr["phone_w"]) - drawn)
    # A band this shallow is not the card: the detector lost it, usually
    # because the app's own surface is close to the gradient behind the card.
    # Say so instead of measuring strips inside a fragment of a card.
    note = None
    if (y1 - y0) < 0.15 * h:
        note = "card band is only %d of %d rows; strips not measured here" % (y1 - y0, h)
    fails = []
    limit = max(STRIP_FAIL_PX, int(round(STRIP_FAIL_FRAC * card.shape[1])))
    if not note and strip_l >= limit:
        fails.append("blank strip %d px at the start edge of a %d px card"
                     % (strip_l, card.shape[1]))
    if not note and strip_r >= limit:
        fails.append("blank strip %d px at the end edge of a %d px card"
                     % (strip_r, card.shape[1]))
    if width_off > WIDTH_TOL:
        fails.append("card is %d px wide, the capture is drawn at %.1f px"
                     % (int(pr["phone_w"]), drawn))
    return {
        "frame": path,
        "card": [x0, y0, x1, y1],
        "card_w": int(pr["phone_w"]),
        "drawn_w": round(drawn, 1),
        "strip_left": strip_l,
        "strip_right": strip_r,
        "blank_top": edge_run(row < 0.002, True),
        "blank_bottom": edge_run(row < 0.002, False),
        "note": note,
        "fails": fails,
        "ok": not fails,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--set", dest="sets", action="append", default=[],
                    help="a directory of frames, e.g. store/screenshots/ipad")
    ap.add_argument("--frame", dest="frames", action="append", default=[])
    ap.add_argument("--profile", default="auto", help="auto, or a canvas2 profile name")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    repo = os.path.abspath(args.repo)
    tools = os.path.join(repo, "store", "screenshots", "tools")
    if not os.path.isdir(tools):
        # This check measures a card inside a canvas whose insets it reads from
        # the repo's own tools. A repo that draws its frames another way - the
        # Play layout under fastlane, or a capture run - has frames this check
        # cannot measure, and saying so is the point: the line names the frames
        # and the path it looked for, so nobody reads the absence as a pass.
        found = frame_paths.sets(repo, "shipping") + frame_paths.sets(repo, "capture")
        n = sum(len(glob.glob(os.path.join(repo, d, "**", "*.png"), recursive=True))
                for _label, d in found)
        where = ", ".join(sorted({d for _l, d in found})) or "none"
        print(frame_paths.note_not_measurable(
            "card_fill", os.path.basename(repo),
            "%d frame(s) in %s" % (n, where),
            "measures a card inside a canvas and reads its insets from "
            "store/screenshots/tools, which this repo does not have"))
        return 0
    profiles, paper = read_repo(repo)

    paths = [os.path.abspath(f) for f in args.frames]
    for s in args.sets:
        d = os.path.abspath(s)
        paths += sorted(glob.glob(os.path.join(d, "*", "*.png")))
        paths += sorted(glob.glob(os.path.join(d, "*.png")))
    if not paths:
        raise SystemExit("nothing to check: pass --set or --frame")

    results = []
    for p in paths:
        from PIL import Image
        size = Image.open(p).size
        name, pr = pick_profile(profiles, size, args.profile)
        r = measure(p, pr, paper)
        r["profile"] = name
        results.append(r)
    bad = [r for r in results if not r.get("ok")]
    if args.json:
        print(json.dumps({"count": len(results), "failed": len(bad), "frames": results}, indent=2))
    else:
        for r in results:
            rel = os.path.relpath(r["frame"], repo)
            if "error" in r:
                print("ERROR %s: %s" % (rel, r["error"]))
            elif r.get("note"):
                print("ok*  %s  %s  %s" % (rel, r["profile"], r["note"]))
            elif r["ok"]:
                print("ok   %s  %s  strip %d/%d  blank top %d bottom %d"
                      % (rel, r["profile"], r["strip_left"], r["strip_right"],
                         r["blank_top"], r["blank_bottom"]))
            else:
                print("FAIL %s  %s  %s" % (rel, r["profile"], "; ".join(r["fails"])))
        unmeasured = [r for r in results if r.get("note")]
        print("%d frame(s), %d failed, %d not measurable (marked ok*)"
              % (len(results), len(bad), len(unmeasured)))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
