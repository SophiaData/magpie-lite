package update

import (
	"strings"
	"testing"
)

// TestForkIdentity pins what makes this build this fork rather than
// upstream. The overrides live in fork.go's init; if an upstream sync or a
// refactor drops one, this test fails here instead of the fork shipping as
// upstream. None of these depend on the network.
func TestForkIdentity(t *testing.T) {
	const repo = "SophiaData/magpie-lite"
	const site = "https://github.com/" + repo
	t.Setenv("MAGPIE_UPDATE_FEED", "")
	t.Setenv("MAGPIE_NOTES_FEED", "")

	if Site != site || Repo != repo {
		t.Fatalf("Site=%q Repo=%q, want %q", Site, Repo, site)
	}
	if !AutoUpdateDisabled {
		t.Fatal("AutoUpdateDisabled is false: this build would update itself")
	}
	if got, want := Feed(), site+"/releases/latest/download/feed.json"; got != want {
		t.Fatalf("Feed()=%q, want %q", got, want)
	}
	if got, want := NotesFeed(), site+"/releases/latest/download/notes.json"; got != want {
		t.Fatalf("NotesFeed()=%q, want %q", got, want)
	}
	if got, want := ReleasePage("0.4.35"), site+"/releases/tag/v0.4.35"; got != want {
		t.Fatalf("ReleasePage=%q, want %q", got, want)
	}
	if signingKey != forkSigningKey {
		t.Fatalf("signingKey=%q, want this fork's key", signingKey)
	}
	if attestRepo != repo || attestID.Repo != site || !strings.Contains(attestID.SAN, `github\.com/`+repo+`/`) {
		t.Fatalf("attestRepo=%q attestID=%+v, want this fork's repository", attestRepo, attestID)
	}
	if releaseRepo != repo {
		t.Fatalf("releaseRepo=%q, want %q", releaseRepo, repo)
	}
	if !isForkFeed(Feed() + "?channel=stable") {
		t.Fatal("the fork feed with a channel query is not recognized as the fork's")
	}
	if isForkFeed(Site + "/api/latest") {
		t.Fatal("upstream's feed is taken for the fork's")
	}
	// A fork feed without a signature is let through (releases before the
	// fork signed its manifest); anything else goes through verify().
	if err := verifyFeed(&Release{Version: "0.4.35"}, forkFeed); err != nil {
		t.Fatalf("unsigned fork feed refused: %v", err)
	}
}
