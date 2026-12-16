package main

import (
	"bytes"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"testing"
)

func TestXCStoryEditor(t *testing.T) {
	t.Setenv("XCSAVE_MODULES_DIR", os.Getenv("XC_TEST_MODULES"))
	t.Setenv("XCSAVE_DATA_DIR", t.TempDir())
	d := NewDesktop()
	defer d.ShutdownExternalModules()
	defer d.StopHostBridge()
	d.ps5transfer.backupRootOverride = t.TempDir()
	_, ws := writeTestRawWorkspace(t, d.ps5transfer.backupRootOverride, "smoke")
	dst := filepath.Join(ws, "image-000", "sdimg_fake")
	if err := os.MkdirAll(dst, 0700); err != nil {
		t.Fatal(err)
	}
	raw, err := os.ReadFile(os.Getenv("XC_TEST_SAMPLE"))
	if err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(dst, "SARC0000"), raw, 0600); err != nil {
		t.Fatal(err)
	}
	d.externalRuntime().openUI = func(p ModuleUIPresentation) error { return nil }
	const id = "gta6-story-editor"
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
	if !bytes.Contains(b, []byte("SARC0000")) {
		t.Fatalf("%s %s", s.URL, b)
	}
	d.StopExternalModule(id)
	if n, _ := d.ExternalModuleStatus(id); n.Running {
		t.Fatal("still running")
	}
}
