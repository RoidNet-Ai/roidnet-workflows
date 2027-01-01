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

The top is reported but not failed: a card may start on its own blank paper.
Two measures are failed, because both defects shipped tonight and neither is
visible in a downscaled preview:

  canvas gap  the card's bottom edge against the canvas bottom, as a share of
              the canvas height. A small mock floating in the upper half of a
              3:4 canvas reads as a broken frame however good the crop reason.
              Musa's rule, 2027-01-01: no more than 25%. On the day it was
              written, 30 of giftplanner's 78 frames broke it while this check
              was green - app-store-ipad en/01 left 35.94% of its canvas empty
              below the card - which is the argument for it being here: a check
              that does not measure a thing certifies the thing it cannot see.
  dead band   paper inside the card below its last row of content, as a share
              of the card's height. The other half of the same defect: a card
              that fills the canvas but stops a third of the way down.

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

# Blank paper below the last row of content, as a share of the card's height.
# 25% is the standing rule. Override with --max-dead-band for a repo whose art is
# mid-repair, and say why in the commit: an override that outlives its reason is
# how a rule stops being one.
MAX_DEAD_BAND = 0.25

# How far a composed card may run past the canvas's bottom edge, as a share of the
# canvas height. A card that continues below the frame is a composition choice and
# is drawn a few tens of pixels past the edge on purpose; a card that is hundreds
# of pixels too tall is a crop by another name, because the canvas clips it and
# slices whatever sits at the frame's own bottom edge. Every band measurement
# looks below the cut and passes in both cases, which is why this needs its own
# number.
CANVAS_OVERFLOW = 0.03

# A repo that cannot meet the rule yet records why, in the tree, where the next
# person will see it before they see a green check. The file's first line is the
# threshold, the rest is the reason. The gate prints it on every run, so a repo
# running with an override says so in the check output and in the fleet report
# rather than looking like a set that passed on its merits.
OVERRIDE_FILE = os.path.join("store", "screenshots", "dead_band_override.txt")


def read_override(repo):
    """(threshold, reason) from the repo's override file, or (None, None)."""
    path = os.path.join(repo, OVERRIDE_FILE)
    if not os.path.isfile(path):
        return None, None
    try:
        lines = [l.rstrip() for l in open(path, encoding="utf-8").read().splitlines()]
    except OSError:
        return None, None
    lines = [l for l in lines if l.strip() and not l.lstrip().startswith("#")]
    if not lines:
        return None, None
    try:
        value = float(lines[0].strip().rstrip("%"))
    except ValueError:
        return None, None
    if value > 1:
        value = value / 100.0
    return value, " ".join(lines[1:]).strip() or "no reason recorded"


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


def canvas_fit(path, canvas_h, tol=CANVAS_OVERFLOW):
    """Does the composed card fit the canvas it was drawn into?

    Read from the composer's sidecar beside the frame, because the pixels cannot
    tell a card that continues past the edge on purpose from one the canvas
    clipped: both leave the card's sides running to the last row. Without a
    sidecar the answer is unknown, and unknown is reported as unknown - a check
    that cannot run must not look like a check that passed.
    """
    side = os.path.splitext(path)[0] + ".json"
    if not os.path.isfile(side):
        return {"fit": "unknown"}
    try:
        meta = json.load(open(side, encoding="utf-8"))
    except Exception:
        return {"fit": "unknown"}
    top, height = meta.get("phone_top"), meta.get("phone_h")
    if top is None or height is None:
        return {"fit": "unknown"}
    over = int(top) + int(height) - int(canvas_h)
    return {"fit": "fits" if over <= tol * canvas_h else "clipped",
            "overflow": over}


def measure(path, pr, paper, max_dead_band=MAX_DEAD_BAND):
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
    fit = canvas_fit(path, h)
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
    blank_bottom = edge_run(row < 0.002, False)
    card_h = int(card.shape[0])
    dead = (blank_bottom / float(card_h)) if card_h else 0.0
    # The card's own bottom edge against the canvas: a small mock on an empty
    # canvas is the same defect as a card that stops early, seen from outside.
    canvas_gap = (h - 1 - y1) / float(h)
    if canvas_gap > max_dead_band:
        fails.append("card ends %d px above the canvas bottom, %.1f%% of the "
                     "canvas empty below it; the rule is %.0f%%"
                     % (h - 1 - y1, canvas_gap * 100, max_dead_band * 100))
    if fit.get("fit") == "clipped":
        fails.append("the composed card is %d px taller than the canvas "
                     "(%.1f%% of its height), so the canvas clips it and the frame "
                     "is a crop whatever row the cut landed on"
                     % (fit["overflow"], 100.0 * fit["overflow"] / h))
    if not note and dead > max_dead_band:
        fails.append("blank band %.1f%% of the card's height below the last row of "
                     "content (%d of %d px); the rule is %.0f%%"
                     % (dead * 100, blank_bottom, card_h, max_dead_band * 100))
    return {
        "canvas_fit": fit,
        "frame": path,
        "card": [x0, y0, x1, y1],
        "card_w": int(pr["phone_w"]),
        "drawn_w": round(drawn, 1),
        "strip_left": strip_l,
        "strip_right": strip_r,
        "blank_top": edge_run(row < 0.002, True),
        "blank_bottom": blank_bottom,
        "dead_band": round(dead, 4),
        "canvas_gap": round(canvas_gap, 4),
        "note": note,
        "fails": fails,
        "ok": not fails,
    }


def selftest():
    """Prove the dead-band rule fails what it should, on frames built to fail.

    A gate nobody has seen fail is a gate that reports clean. This builds two
    cards from the same code: one whose content runs to three quarters of the
    card's height, and one that stops at half. The first must pass, the second
    must fail with the band in the message, and the same frame must pass when the
    threshold is lifted - which is what an override is for.
    """
    import tempfile
    from PIL import Image

    pr = {"W": 400, "H": 800, "phone_w": 320, "radius": 0,
          "screen_w": 320, "phone_scale": 1.0}
    paper = (255, 255, 255)
    ink = (0, 0, 0)
    behind = (120, 60, 100)  # far enough from both that neither reads as the gradient
    card_y0, card_y1, card_x0, card_x1 = 100, 700, 40, 360
    card_h = card_y1 - card_y0

    def build(ink_frac, card_bottom=None, side=None):
        bottom = card_bottom or card_y1
        a = np.zeros((pr["H"], pr["W"], 3), dtype=np.uint8)
        a[:, :] = behind
        a[card_y0:bottom, card_x0:card_x1] = paper
        stop = card_y0 + int((bottom - card_y0) * ink_frac)
        a[card_y0 + 8:stop, card_x0 + 8:card_x1 - 8] = ink
        f = os.path.join(tempfile.mkdtemp(), "card.png")
        Image.fromarray(a).save(f)
        if side:
            json.dump(side, open(os.path.splitext(f)[0] + ".json", "w"))
        return f

    ok_frame = build(0.80)
    bad_frame = build(0.50)
    # A card that fills its own height but ends halfway up the canvas: the defect
    # that was green while 30 of giftplanner's 78 frames had it.
    short_canvas = build(0.90, card_bottom=400)
    r_ok = measure(ok_frame, pr, paper)
    r_bad = measure(bad_frame, pr, paper)
    r_lifted = measure(bad_frame, pr, paper, max_dead_band=0.60)
    r_canvas = measure(short_canvas, pr, paper)
    # A card the canvas cannot hold: it looks identical to one that continues
    # past the edge on purpose, so only the composer's own numbers can tell them
    # apart. Built with a sidecar that says the card is 300 px too tall.
    clipped = build(0.90, card_bottom=pr["H"] - 1,
                    side={"phone_top": card_y0, "phone_h": pr["H"] - card_y0 + 300})
    r_clipped = measure(clipped, pr, paper)
    # The same frame with a card that runs a few pixels past the edge, which is
    # how a page that continues is drawn.
    continues = build(0.90, card_bottom=pr["H"] - 1,
                      side={"phone_top": card_y0, "phone_h": pr["H"] - card_y0 + 10})
    r_continues = measure(continues, pr, paper)
    fails = []
    if not r_ok.get("ok"):
        fails.append("a card with 20% paper below its content failed: %s" % r_ok.get("fails"))
    if r_bad.get("ok"):
        fails.append("a card with 50% paper below its content passed")
    elif not any("blank band" in f for f in r_bad["fails"]):
        fails.append("the failure did not name the blank band: %s" % r_bad["fails"])
    if r_clipped.get("ok"):
        fails.append("a card 300 px taller than its canvas passed")
    elif not any("taller than the canvas" in f for f in r_clipped["fails"]):
        fails.append("the clipped card failed without saying it is taller than the "
                     "canvas: %s" % r_clipped["fails"])
    if not r_continues.get("ok"):
        fails.append("a card running 10 px past the edge failed: %s"
                     % r_continues.get("fails"))
    if not r_lifted.get("ok"):
        fails.append("the same frame did not pass with the threshold lifted: %s"
                     % r_lifted.get("fails"))
    if r_canvas.get("ok"):
        fails.append("a card ending halfway up the canvas passed")
    elif not any("canvas" in f for f in r_canvas["fails"]):
        fails.append("the canvas failure did not name the canvas: %s" % r_canvas["fails"])
    for f in fails:
        print("FAIL selftest: " + f)
    if not fails:
        print("card_fill self-test: 20% paper passes, 50% paper fails and names the "
              "band, a card ending halfway up the canvas fails on the canvas gap, "
              "a card 300 px taller than its canvas fails as a crop by another name, "
              "a card running 10 px past the edge passes, and the same frame passes "
              "once the threshold is lifted")
    return 1 if fails else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--set", dest="sets", action="append", default=[],
                    help="a directory of frames, e.g. store/screenshots/ipad")
    ap.add_argument("--frame", dest="frames", action="append", default=[])
    ap.add_argument("--profile", default="auto", help="auto, or a canvas2 profile name")
    ap.add_argument("--max-dead-band", type=float, default=None,
                    help="blank paper below the last row, as a share of the card's "
                         "height (default 0.25, or the repo's override file)")
    ap.add_argument("--why", default="",
                    help="the reason for a raised --max-dead-band; required with it")
    ap.add_argument("--selftest", action="store_true",
                    help="prove the dead-band rule fails a frame it should, then exit")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    repo = os.path.abspath(args.repo)
    file_max, file_why = read_override(repo)
    max_dead_band = args.max_dead_band if args.max_dead_band is not None else (
        file_max if file_max is not None else MAX_DEAD_BAND)
    if args.max_dead_band is not None and args.max_dead_band > MAX_DEAD_BAND:
        if not args.why.strip():
            raise SystemExit("a raised --max-dead-band needs --why: an override that "
                             "nobody wrote down is a rule that stopped existing")
    override = None
    if max_dead_band > MAX_DEAD_BAND:
        override = {"max_dead_band": max_dead_band,
                    "why": args.why.strip() or file_why,
                    "source": "--max-dead-band" if args.max_dead_band is not None
                              else OVERRIDE_FILE}
        print("OVERRIDE dead band %.0f%% (rule %.0f%%): %s [%s]"
              % (max_dead_band * 100, MAX_DEAD_BAND * 100,
                 override["why"], override["source"]))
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
        r = measure(p, pr, paper, max_dead_band)
        r["profile"] = name
        if override:
            r["override"] = override
        results.append(r)
    bad = [r for r in results if not r.get("ok")]
    if args.json:
        print(json.dumps({"count": len(results), "failed": len(bad),
                          "max_dead_band": max_dead_band,
                          "override": override,
                          "frames": results}, indent=2))
    else:
        for r in results:
            rel = os.path.relpath(r["frame"], repo)
            if "error" in r:
                print("ERROR %s: %s" % (rel, r["error"]))
            elif r.get("note"):
                print("ok*  %s  %s  %s" % (rel, r["profile"], r["note"]))
            elif r["ok"]:
                print("ok   %s  %s  strip %d/%d  dead band %.1f%%  canvas gap %.1f%%"
                      % (rel, r["profile"], r["strip_left"], r["strip_right"],
                         r.get("dead_band", 0) * 100, r.get("canvas_gap", 0) * 100))
            else:
                print("FAIL %s  %s  %s" % (rel, r["profile"], "; ".join(r["fails"])))
        unmeasured = [r for r in results if r.get("note")]
        print("%d frame(s), %d failed, %d not measurable (marked ok*)"
              % (len(results), len(bad), len(unmeasured)))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
