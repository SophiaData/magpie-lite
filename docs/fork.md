# This fork

`SophiaData/magpie-lite` builds [yetone/magpie](https://github.com/yetone/magpie) and
publishes and updates from this repository's Releases. What it changes is
listed below; everything else is upstream's.

## The commits

Each upstream version starts from a baseline commit on `main`:

- `upstream: vX.Y.Z` — the tree of that upstream tag.
- `fork: ...` — the changes below, in one or more commits after it.

The fork's own patch is therefore `git diff <last upstream commit>..HEAD`:
one diff to carry to the next upstream version.

## The changes

- **Updates come from here.** `internal/update` reads `feed.json` and
  `notes.json` from `releases/latest/download` of this repository (`Feed`,
  `NotesFeed`, `ReleasePage`), and `AutoUpdateDisabled` keeps automatic
  checks, downloads and restarts off: `magpie update` and Settings' Check
  are the ways an update happens. All download source settings read the
  fork's default manifest over HTTPS from GitHub. Downloads are checked
  against the SHA-256 in that manifest, and a release is installed only when
  its `SHA256SUMS` carry a signature that verifies against this fork's key
  (`signingKey` in `internal/update/signed.go`). The private half is this
  repository's `UPDATE_SIGNING_KEY` secret and nowhere else: the release
  workflow signs the checksums with it and publishes `SHA256SUMS`,
  `SHA256SUMS.sig`, and the same pair inside `feed.json` (`signed`). From the
  next release on, every release of this fork is above upstream's
  `firstAttested`, so each file is also attested by this repository's release
  workflow and checked against it (`internal/update/attest.go`); releases up
  to v0.4.25 carry neither a signature nor an attestation. A build still
  holding upstream's key refuses these releases, so the first install of a
  fork-key build is by hand: the `dmg` on macOS, the matching binary on
  Windows and Linux.
- **No partners.** The partner list is not offered at all rather than
  switched off: `partnersSource` answers none whatever the environment
  says, so no list is fetched and the add sheet has no
  "Partners · magpie's sponsors" section. Upstream's partner-feed tests
  stay in the tree behind the `upstream_partners` build tag instead of
  being deleted, so upstream changes to those tests do not block sync.
- **This repository's release workflow.** `.github/workflows/release.yml`
  builds the Windows, Linux and macOS apps and the terminal builds here, and
  publishes them with the `feed.json` and `notes.json` this build reads. Each
  macOS build produces a `zip` for `magpie update` and a `dmg` for a manual
  drag-to-Applications install: the app is copied into a fixed-size image and
  that copy's signature is verified before the image is compressed, as
  `hdiutil create -srcfolder` sized its own image by guess on one runner and
  filled it. The release is created as a draft, every asset is uploaded, and
  only then is it made Latest (so `releases/latest/download` never serves
  half a release), and the workflow refuses to publish unless Test passed on
  the same commit.
- **Test on ubuntu, and Windows compiles; macOS on a schedule.** `test.yml`
  runs the whole suite on ubuntu, compiles it on Windows with the native
  checks that suite leaves out, and runs it on a macOS runner in
  `test-macos.yml` daily and when asked — that takes about half an hour
  there, and a release waits for `test.yml`'s run. `docker.yml` builds and
  starts the image when asked, and pushes nothing.
- **Upstream daily, taken in one go when it is green.**
  `.github/workflows/sync-upstream.yml` looks for the newest stable upstream
  tag once a day and when asked: it replays this fork's patch (the commit
  `upstream: v…` to `main`) on that tag, keeps this fork's pages where they
  conflict, and leaves `.github/workflows` as `main` has it — upstream's
  pipelines are not adopted, and a push carrying them is refused to the
  workflow token anyway. The tree is pushed to `sync/upstream-<version>`,
  tested by a `workflow_dispatch` run of `test.yml` there, and only a green
  run is fast-forwarded into `main`; then the next patch version is
  published. Lines this fork had patched that upstream has since fixed
  itself are dropped as `duplicate key` reports from `go vet`, and only
  those; a route upstream adds that the parity test asks a note on gets
  that line in the test's `notYet` map; anything else either check finds is
  left to a person. A conflict, a red run, or a failed release leaves
  `main` alone and opens one issue whose title starts with
  `[sync-upstream]`; a release closes those again.
- **A failed sync is handed over as an issue.** Every failure writes to one
  issue labelled `upstream-sync` and assigned to its maintainer, and later
  failures comment on it instead of opening another. The issue names the
  tag, the step, the run, and — for a conflict — the files and the commands
  to replay it by hand. What happens next depends on what it says:
  - a conflict in code this fork also changed is resolved by hand on a
    branch, then tested and fast-forwarded like a sync;
  - a test this fork had patched that upstream changed is fixed the same
    way, then replayed;
  - upstream's own bug (its tests red on a clean tree) is left to upstream,
    recorded in the issue, and the daily run tries the next tag;
  - a failure to push or publish is re-run once the cause is known.
  Nothing is published until a run on the exact commit passes, and every
  path ends by closing the issue.
- **A held request's report names the wait it was in.** The 504 goes out
  before the report is written and the client closes it at once, which ends
  the waits: the report takes what the request was waiting in before the
  answer, so a request still waiting for its image description says
  "(under way)".

## Taking an upstream version

```sh
git fetch --depth 1 upstream refs/tags/v0.1.NNNN   # upstream: yetone/magpie
git read-tree --reset -u FETCH_HEAD
git commit -m "upstream: v0.1.NNNN"
git diff <last upstream commit>..<previous HEAD> | git apply -3
```

`-3` leaves the changes as conflicts where upstream moved under them;
resolve them, then run what a release needs:

`README.md` and `README.zh-CN.md` are this fork's: upstream's describe a
download from its own site and its sponsors, so a conflict there is resolved
with this fork's version kept.

```sh
gofmt -l $(git diff --name-only HEAD)
go vet -tags nogui ./...                     # GOOS=windows and GOOS=linux
go build -tags production .                  # GOOS=windows, the desktop app
GOOS=linux go build -tags nogui .
go test -tags nogui ./...                    # -timeout 45m; CI runs it too
```

Commit the result (`fork: ...`), push `main`, trigger Test on that commit,
and release only once its run is green: the Release workflow needs a
successful Test run for the same commit. That run is ubuntu and Windows; run
Test (macOS) by hand when the change touches something a Mac would catch.

## What this fork does not do

- **No Developer ID signature or notarization.** The macOS app is ad-hoc
  signed. Updates verify the feed SHA-256 and code-signature integrity, but
  an ad-hoc signature does not identify a developer or team. Gatekeeper may
  require the user to right-click the app and choose Open on first launch.
- **No Stable channel.** The feed is the static `feed.json` of the newest
  release, which carries one release whatever channel is asked for: Stable
  lists the same newest release as every channel.
- **No switch for the automatic-update row.** Settings still shows it as set
  (On, every six hours) although this build never checks by itself; the row
  is upstream's and hiding it would be a GUI change of its own. `magpie
  update auto` says the truth when asked.

## Building and installing here

Go 1.26.8 as `go.mod` says. On Windows, `make release-windows
VERSION=v0.2.N` builds the desktop app with `CGO_ENABLED=0` (no GTK). On a
macOS runner, `make release-darwin VERSION=v0.2.N` builds and ad-hoc signs
`dist/magpie-darwin-<arch>.zip` (what `magpie update` fetches) and a
`magpie-darwin-<arch>.dmg` with a drag-to-Applications layout for manual
installs; neither is Developer ID signed or notarized.
`make release-cli TARGETS="windows/amd64 linux/amd64" VERSION=v0.2.N`
builds terminal versions. Linux desktop builds with `make release-linux` and
needs GTK 3 plus WebKitGTK 4.1.

To put a build in use:

1. Quit the running magpie from its tray icon (Windows refuses to replace a
   running exe), and check no `magpie` process is left.
2. Copy the previous `magpie.exe` aside as `magpie.exe.bak-<old version>-<date>`.
3. Copy `dist/magpie-windows-amd64.exe` over
   `E:\dev-day\magpie-deploy\bin\magpie.exe`.
4. Start it through explorer (`explorer.exe <path>`) so it outlives the shell
   that started it.
5. Check `magpie --version`, and that `http://127.0.0.1:3425/v1/models`
   answers.

The previous binary stays beside it; putting `magpie.exe.bak-...` back is the
rollback.
