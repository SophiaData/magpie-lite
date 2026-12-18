package gui

import (
	"testing"

	"github.com/yetone/magpie/internal/provider"
)

func TestDiscoverOmitsCachedPluginPartners(t *testing.T) {
	t.Setenv("MAGPIE_PARTNERS", "https://example.invalid/partners")
	t.Cleanup(provider.PartnersForTest([]provider.Partner{
		{PresetDef: provider.PresetDef{ID: "notes", Name: "Notes Sync"}, Plugin: "@notes/magpie-sync"},
	}))
	if got := pluginPartners(); len(got) != 0 {
		t.Fatalf("Discover listed cached plugin partners: %v", got)
	}
}
