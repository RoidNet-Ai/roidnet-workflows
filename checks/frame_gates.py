#!/usr/bin/env python3
"""Two gates that catch the two classes the 25 December sweep found.

  dimensions  a committed frame whose size is not the canvas the composer draws
              now. The canvas changed on 22 December and two sets kept the old
              size for days; nothing in the fleet compared the two numbers.

  staleness   a frame older than the capture it was cut from. The frame then
              shows a picture the app no longer produces, and every proof that
              compares two renders of the same config passes, because both use
              the old capture.

Both read the repo's own composer: set_config declares the frames and their
captures, canvas2 declares the canvases. Nothing here re-implements either.

  python3 frame_gates.py --repo /tmp/repos/ibsdiary
  python3 frame_gates.py --fleet /tmp/repos

Coverage, corrected on 26 December: the dimension gate reads every committed
frame and needs nothing but canvas2. The staleness gate needs a frame list and a
resolvable capture per frame; it reads FRAMES where a composer declares it and
falls back to APPLE otherwise, which took the fourteen repos read that morning
from 98 frames of 25 to 290 of 290. It is still a prompt, not a proof: a capture
can change in a way that leaves one frame's pixels identical, and the answer is
to re-render that frame.

A repo that carries committed frames and yields none is NOT MEASURED and the
gate exits 1 naming it. Before that change it printed "checked 0 frames", which
reads as a clean repo and is how ten of the fourteen went unread. A frame whose capture moved is not necessarily stale: a
capture can change in a way that leaves one frame's pixels identical, and the
answer is to re-render that frame and see. The gate names the frame; the render
decides.
"""
import argparse
import importlib.util
import os
import subprocess
import sys

PROFILES = {"app-store": "apple", "google-play": "play", "ipad": "ipad"}


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def git_ct(repo, path):
    r = subprocess.run(["git", "-C", repo, "log", "-1", "--format=%ct", "--", path],
                       capture_output=True, text=True)
    out = r.stdout.strip()
    return int(out) if out.isdigit() else None


def frames_of(repo):
    """(profile, lang, index, path) for every committed frame, numbered the way
    the composer numbers them."""
    cfg = load(os.path.join(repo, "store/screenshots/tools/set_config.py"), "cfg_" + os.path.basename(repo))
    frames = getattr(cfg, "FRAMES", None)
    if frames is None:
        # Not every composer declares FRAMES. The ones that declare APPLE and PLAY
        # (petrecords and nine others of the fourteen read on 26 December) were
        # read by the size pass and by nothing else, because this function gave up
        # on them: the gate then printed "checked 0 frames", which reads as a repo
        # nobody looked at. APPLE is the same shape - one entry per frame, the
        # capture name first - so the staleness pass can run on it.
        apple = getattr(cfg, "APPLE", None)
        if not apple:
            return
        frames = [{"capture": e[0]} for e in apple if isinstance(e, (list, tuple)) and e]
        if not frames:
            return
    for store, profile in (("app-store", "apple"), ("google-play", "play"), ("ipad", "ipad")):
        base = os.path.join(repo, "store/screenshots", store)
        if not os.path.isdir(base):
            continue
        key = "apple" if profile == "ipad" else profile
        shipped = [f for f in frames if key in f.get("stores", ("apple", "play"))]
        for lang in sorted(os.listdir(base)):
            d = os.path.join(base, lang)
            if not os.path.isdir(d):
                continue
            for i, f in enumerate(shipped, start=1):
                p = os.path.join(d, "%02d.png" % i)
                if os.path.exists(p):
                    yield cfg, profile, lang, f, p


def capture_path(repo, cfg, profile, lang, name):
    d = cfg.APP.get("captures_dir") or os.path.join("test", "goldens")
    prefix = lang + ("_tablet" if profile == "ipad" else "") + ("_play" if profile == "play" else "")
    return os.path.join(d, prefix + "_" + name + ".png")


def dims_only(repo, canvas2):
    """Every committed frame's size against the canvas its repo draws now.

    Returns (bad, seen). seen is the point: this pass reads every committed frame
    and needs no set_config shape, while the staleness pass needs a FRAMES list
    and a resolvable capture per frame. Reporting one number for both made a repo
    with 24 dimension-checked frames print "checked 0 frames", which reads as a
    repo nobody looked at - the clean-report-from-a-check-that-did-nothing shape
    this lane exists to catch, in the gate itself.
    """
    bad, seen = [], 0
    for store, profile in PROFILES.items():
        base = os.path.join(repo, "store/screenshots", store)
        if not os.path.isdir(base):
            continue
        want = (canvas2.PROFILES[profile]["W"], canvas2.PROFILES[profile]["H"])
        for lang in sorted(os.listdir(base)):
            d = os.path.join(base, lang)
            if not os.path.isdir(d):
                continue
            for f in sorted(os.listdir(d)):
                if not f.endswith(".png"):
                    continue
                from PIL import Image
                seen += 1
                got = Image.open(os.path.join(d, f)).size
                if got != want:
                    bad.append("%s/%s/%s %sx%s want %sx%s" % (store, lang, f, got[0], got[1], want[0], want[1]))
    return bad, seen


def check(repo):
    tools = os.path.join(repo, "store/screenshots/tools")
    if not os.path.exists(os.path.join(tools, "set_config.py")):
        return None
    canvas2 = load(os.path.join(tools, "canvas2.py"), "canvas2_" + os.path.basename(repo))
    dims, dims_seen = dims_only(repo, canvas2)
    stale, n = [], 0
    for cfg, profile, lang, frame, path in frames_of(repo) or ():
        n += 1
        name = frame.get("capture")
        if not isinstance(name, str):
            continue          # per-profile capture names: not measured, not clean
        cap = capture_path(repo, cfg, profile, lang, name)
        cap_abs = os.path.join(repo, cap)
        if os.path.exists(cap_abs):
            a, b = git_ct(repo, path), git_ct(repo, cap)
            if a and b and b > a:
                stale.append(path.split("store/screenshots/")[-1])
    return n, dims, stale, dims_seen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo")
    ap.add_argument("--fleet")
    args = ap.parse_args()
    repos = [args.repo] if args.repo else sorted(
        os.path.join(args.fleet, d) for d in os.listdir(args.fleet))
    total = bad_dims = bad_stale = dims_total = 0
    unread = []
    for r in repos:
        out = check(r)
        if not out:
            # No set_config means the gate cannot read the repo at all. If the repo
            # still carries frames under a known layout, that is unmeasured, not
            # clean, and it is named.
            loose = []
            for store in PROFILES:
                base = os.path.join(r, "store/screenshots", store)
                for lang in (sorted(os.listdir(base)) if os.path.isdir(base) else []):
                    d = os.path.join(base, lang)
                    if os.path.isdir(d):
                        loose += [f for f in os.listdir(d) if f.endswith(".png")]
            if loose:
                unread.append(os.path.basename(r.rstrip("/")) + " (no set_config)")
            continue
        n, dims, stale, dims_seen = out
        total += n
        dims_total += dims_seen
        bad_dims += len(dims)
        bad_stale += len(stale)
        name = os.path.basename(r.rstrip("/"))
        if dims_seen and n == 0:
            unread.append(name)
        if dims or stale or n < dims_seen:
            print("%-38s frames %-3d measured for staleness %-3d DIM %d STALE %d"
                  % (name, dims_seen, n, len(dims), len(stale)))
            for d in dims:
                print("    DIM   " + d)
            for s in stale:
                print("    STALE " + s)
    print("checked %d frames for size and %d for staleness in %d repos: "
          "%d dimension mismatches, %d stale frames"
          % (dims_total, total, len([r for r in repos if os.path.isdir(r)]), bad_dims, bad_stale))
    if unread:
        # A repo with committed frames that the gate could not read is not clean,
        # it is unmeasured. Saying so and failing is the only honest pair.
        print("NOT MEASURED: %d repo(s) carry committed frames and the gate read "
              "none of them for staleness: %s" % (len(unread), ", ".join(unread)))
        sys.exit(1)


if __name__ == "__main__":
    main()
