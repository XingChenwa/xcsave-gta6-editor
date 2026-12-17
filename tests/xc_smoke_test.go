package main

import (
	"bytes"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestXCStoryEditor(t *testing.T) {
	archive := os.Getenv("XC_TEST_ARCHIVE")
	if archive != "" {
		t.Setenv("XCSAVE_MODULES_DIR", t.TempDir())
	} else {
		t.Setenv("XCSAVE_MODULES_DIR", os.Getenv("XC_TEST_MODULES"))
	}
	t.Setenv("XCSAVE_DATA_DIR", t.TempDir())
	d := NewDesktop()
	defer d.ShutdownExternalModules()
	defer d.StopHostBridge()
	if archive != "" {
		p, err := d.InspectLocalModule(archive)
		if err != nil {
			t.Fatal(err)
		}
		if p.ID != "gta6-story-editor" {
			t.Fatal("unexpected module id")
		}
		if err := d.InstallLocalModule(p.Path, p.Digest); err != nil {
			t.Fatal(err)
		}
		t.Log("Inspected and installed", p.Version)
	}
	d.ps5transfer.backupRootOverride = t.TempDir()
	_, ws := writeTestRawWorkspace(t, d.ps5transfer.backupRootOverride, "smoke")
	dst := filepath.Join(ws, "image-000", "sdimg_fake")
	if err := os.MkdirAll(filepath.Join(dst, "sce_sys"), 0700); err != nil {
		t.Fatal(err)
	}
	sfo := buildTestParamSFO(map[string][]byte{"TITLE_ID": []byte("PPSA01547\x00")})
	if err := os.WriteFile(filepath.Join(dst, "sce_sys", "param.sfo"), sfo, 0600); err != nil {
		t.Fatal(err)
	}
	for _, name := range []string{"SARC0000", "memory.dat"} {
		raw, err := os.ReadFile(filepath.Join(os.Getenv("XC_TEST_SAMPLE"), name))
		if err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(filepath.Join(dst, name), raw, 0600); err != nil {
			t.Fatal(err)
		}
	}
	d.externalRuntime().openUI = func(p ModuleUIPresentation) error { return nil }
	const id = "gta6-story-editor"
	modules := d.ExternalModules()
	if len(modules) != 1 || modules[0].ID != id {
		t.Fatalf("expected one GTA VI module, found %d modules", len(modules))
	}
	m := modules[0]
	if !m.Compatible || m.WorkspaceMode != "required" || len(m.GameNames) != 3 || len(m.Capabilities) != 3 {
		t.Fatalf("unexpected module features: %+v", m.ModuleFeatures)
	}
	for _, src := range []string{m.CoverDataURL, m.HeroDataURL, m.IconDataURL} {
		if !strings.HasPrefix(src, "data:image/") {
			t.Fatal("missing module artwork")
		}
	}
	if _, err := d.LaunchExternalModule(id, "smoke"); err != nil {
		t.Fatal(err)
	}
	s := waitExternalModuleState(t, d, id, "running")
	req, err := http.NewRequest("GET", s.URL+"api/state", nil)
	if err != nil {
		t.Fatal(err)
	}
	req.Header.Set("X-XC-Editor", "1")
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatal(err)
	}
	defer resp.Body.Close()
	b, _ := io.ReadAll(resp.Body)
	if !bytes.Contains(b, []byte("SARC0000")) || !bytes.Contains(b, []byte("memory.dat")) ||
		!bytes.Contains(b, []byte("ASAV")) || !bytes.Contains(b, []byte("JSAV")) {
		t.Fatal("expected both story formats")
	}
	d.StopExternalModule(id)
	if n, _ := d.ExternalModuleStatus(id); n.Running {
		t.Fatal("still running")
	}
}
