#!/usr/bin/env python3
"""Re-apply this fork's hooks inside upstream's update package, by anchor.

sync-upstream rebuilds the fork's patch and replays it on a fresh upstream
tree with `git apply --3way`. Context diffs conflict whenever upstream
rewrites the lines around a fork change -- exactly what happened when
upstream moved latestAt into macos.go and reworded latestFrom. The handful
of edits this fork makes inside upstream's update files are tiny (a const
block, two calls, a four-line guard, three one-liners), and each can be
found by a stable anchor -- a declaration, a call, a signature -- rather
than by the lines around it. So they live here: the sync keeps those files
out of the patch and runs this script on the fresh upstream tree instead.

Every rule is idempotent. A rule whose anchor is gone (or no longer unique)
is reported by id; only that rule needs a human, not a hand-merged file.

    python3 build/fork_hooks.py [--check]

--check reports what would change without writing anything.
"""

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

SITE_BLOCK = '''// Site is this build's home: the GitHub repository its releases are
// published in.
const Site = "https://github.com/SophiaData/magpie-lite"

// Repo is the GitHub repository (owner/name) this build's releases and
// notes come from.
const Repo = "SophiaData/magpie-lite"

// AutoUpdateDisabled is this build's own choice: it never asks for a newer
// version by itself, on any setting. A check the user asks for (Settings'
// Check, `magpie update`) still works.
const AutoUpdateDisabled = true

// feedAsset is a file this build's newest release carries: release.yml
// builds the update feed and the notes feed beside the binaries, so
// releases/latest/download always serves the newest one.
const feedAsset = "https://github.com/" + Repo + "/releases/latest/download/"
'''

MACOS_HOOK = (
    "\t// the fork's own feed is read as it is: no macOS hold, no fallback\n"
    "\tif isForkFeed(feed) {\n"
    "\t\treturn latestFrom(ctx, feed, lang)\n"
    "\t}\n"
)

# Every rule: the file, the anchor to find, and the text that shows the
# fork's edit is already in place. `repl` defaults to the rule's text.
RULES = [
    dict(
        id="update/consts",
        file="internal/update/update.go",
        find=r'(?m)^(//[^\n]*\n)*const Site = "[^"]*"\n',
        repl=SITE_BLOCK,
        done=r'(?m)^const Repo = "SophiaData/magpie-lite"$',
    ),
    dict(
        id="update/fetch-feed",
        file="internal/update/update.go",
        find=r'res, err := source\.Do\(client, req\)',
        repl="res, err := fetchFeed(client, req, feed)",
        done=r'res, err := fetchFeed\(client, req, feed\)',
    ),
    dict(
        id="update/verify-feed",
        file="internal/update/update.go",
        find=r'if err := r\.verify\(\); err != nil \{',
        repl="if err := verifyFeed(&r, feed); err != nil {",
        done=r'if err := verifyFeed\(&r, feed\); err != nil \{',
    ),
    dict(
        id="macos/feed-shortcut",
        file="internal/update/macos.go",
        find=r'func latestAt\(ctx context\.Context, feed, lang, channel string\) \(\*Release, error\) \{\n',
        repl=None,  # filled below: the signature plus the hook
        done=r'if isForkFeed\(feed\) \{\n\t\treturn latestFrom\(ctx, feed, lang\)',
    ),
    dict(
        id="fallback/release-repo",
        file="internal/update/fallback.go",
        find=r'(?m)^const releaseRepo = "yetone/magpie-releases"$',
        repl="const releaseRepo = Repo",
        done=r'(?m)^const releaseRepo = Repo$',
    ),
    dict(
        id="notes/release-page",
        file="internal/update/notes.go",
        find=r'return "https://github\.com/yetone/magpie-releases/releases/tag/v" \+ strings\.TrimPrefix',
        repl='return "https://github.com/" + Repo + "/releases/tag/v" + strings.TrimPrefix',
        done=r'return "https://github\.com/" \+ Repo \+ "/releases/tag/v" \+ strings\.TrimPrefix',
    ),
    dict(
        id="attest/attest-repo-var",
        file="internal/update/attest.go",
        find=r'(?m)^const attestRepo = "yetone/magpie-releases"$',
        repl="var attestRepo = \"yetone/magpie-releases\"",
        done=r'(?m)^var attestRepo = "yetone/magpie-releases"$',
    ),
]


def main(argv):
    check = "--check" in argv
    failed = []
    for rule in RULES:
        path = ROOT / rule["file"]
        text = path.read_text(encoding="utf-8")
        if re.search(rule["done"], text):
            print(f"ok      {rule['id']}: already in place")
            continue
        matches = list(re.finditer(rule["find"], text))
        if len(matches) != 1:
            failed.append((rule, len(matches)))
            print(f"FAILED  {rule['id']}: anchor matched {len(matches)} times in {rule['file']}")
            continue
        repl = rule["repl"]
        if repl is None:
            repl = matches[0].group(0) + MACOS_HOOK
        else:
            # allow regex backreferences; literal text by default
            repl = re.sub(r"\\([0-9])", lambda m: matches[0].group(int(m.group(1))), repl)
        text = text[: matches[0].start()] + repl + text[matches[0].end() :]
        print(f"applied {rule['id']}: {rule['file']}")
        if not check:
            path.write_text(text, encoding="utf-8")
    if failed:
        print("\nmissing anchors:", ", ".join(r["id"] for r, _ in failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
