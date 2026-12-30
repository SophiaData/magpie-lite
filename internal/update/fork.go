// Package-level overrides that make this fork itself, kept in one file.
//
// Upstream files name the upstream site, release repository, signing key and
// attestation repository in constants and package vars. Rather than editing
// each of those files (and colliding with upstream every time it touches
// them), this fork leaves them as upstream wrote them and points them at
// itself from init, before anything can call them. The only edits this fork
// still makes inside upstream files are the hooks that cannot be expressed
// as a variable: the feed URL in update.go (Site, Repo, feedAsset), the two
// calls in latestFrom, the feed shortcut at the top of latestAt (macos.go),
// releaseRepo (fallback.go), ReleasePage (notes.go) and attestRepo being a
// var (attest.go). build/fork_hooks.py re-applies those by anchor after an
// upstream sync.

package update

import (
	"net/http"
	"regexp"
	"strings"

	"github.com/yetone/magpie/internal/source"
)

// The fork's own identities, all derived from the fork's repository.
const (
	// forkRepo is this fork's GitHub repository (owner/name).
	forkRepo = Repo
	// forkSite is this fork's home, where its releases live.
	forkSite = Site
	// forkFeed is the update manifest: feed.json on the newest release.
	forkFeed = feedAsset + "feed.json"
	// forkSigningKey is the public half (base64, raw 32 bytes) of this
	// fork's update signing key. The private half is the UPDATE_SIGNING_KEY
	// secret of SophiaData/magpie-lite and nowhere else.
	forkSigningKey = "TCWXgV9TRb3pQndm+HK3MLJOTGjOa3JeNFxZMYJawU0="
)

func init() {
	signingKey = forkSigningKey
	attestRepo = forkRepo
	// attestID was built from the upstream constants above when the vars
	// were initialised; rebuild the parts that name the repository.
	attestID.SAN = `^https://github\.com/` + regexp.QuoteMeta(forkRepo) + `/\.github/workflows/release\.yml@refs/(heads/main|tags/v[0-9A-Za-z.+-]+)$`
	attestID.Repo = forkSite
	siteFeed = forkFeed
	notesFeed = feedAsset + "notes.json"
}

// isForkFeed matches this fork's update manifest, with or without the
// language and channel query parameters.
func isForkFeed(feed string) bool {
	base, _, _ := strings.Cut(feed, "?")
	return base == forkFeed
}

// fetchFeed fetches the update feed. This fork's feed is asked of GitHub
// itself: a download mirror may stand in for the binaries, not for the
// manifest that names them.
func fetchFeed(c *http.Client, req *http.Request, feed string) (*http.Response, error) {
	if isForkFeed(feed) {
		return c.Do(req)
	}
	return source.Do(c, req)
}

// verifyFeed holds the feed to its signature. A fork release published
// before the fork signed its manifest carries no Signed block and is let
// through on the feed's own hashes, as upstream lets its pre-signing
// releases through; anything signed is checked as upstream checks it.
func verifyFeed(r *Release, feed string) error {
	if isForkFeed(feed) && r.Signed == nil {
		return nil
	}
	return r.verify()
}
