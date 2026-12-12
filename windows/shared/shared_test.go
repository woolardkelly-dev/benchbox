package shared

import (
	"strings"
	"testing"
)

func TestSetWSLConfig(t *testing.T) {
	cases := []struct{ in, want, old string; changed bool }{
		{"", "[wsl2]\nnetworkingMode=mirrored\n", "", true},
		{"[wsl2]\r\nmemory=8GB\r\n", "[wsl2]\r\nnetworkingMode=mirrored\r\nmemory=8GB\r\n", "", true},
		{"[wsl2]\nnetworkingMode=NAT\nmemory=8GB\n", "[wsl2]\nnetworkingMode=mirrored\nmemory=8GB\n", "NAT", true},
		{"[wsl2]\nnetworkingmode = mirrored\n", "[wsl2]\nnetworkingmode = mirrored\n", "mirrored", false},
		{"[experimental]\nautoMemoryReclaim=gradual\n", "[experimental]\nautoMemoryReclaim=gradual\n\n[wsl2]\nnetworkingMode=mirrored\n", "", true},
		{"[wsl2]\n# networkingMode=NAT\n", "[wsl2]\nnetworkingMode=mirrored\n# networkingMode=NAT\n", "", true},
	}
	for _, c := range cases {
		got, old, ch := SetWSLConfig(c.in, "networkingMode", "mirrored")
		if got != c.want || old != c.old || ch != c.changed {
			t.Errorf("SetWSLConfig(%q) = %q, %q, %v; want %q, %q, %v", c.in, got, old, ch, c.want, c.old, c.changed)
		}
	}
}

func TestUnsetWSLConfig(t *testing.T) {
	in := "[wsl2]\nmemory=8GB\n"
	set, old, _ := SetWSLConfig(in, "networkingMode", "mirrored")
	if back := UnsetWSLConfig(set, "networkingMode", old); back != in {
		t.Errorf("round trip: %q", back)
	}
	set, old, _ = SetWSLConfig("[wsl2]\nnetworkingMode=NAT\n", "networkingMode", "mirrored")
	if back := UnsetWSLConfig(set, "networkingMode", old); back != "[wsl2]\nnetworkingMode=NAT\n" {
		t.Errorf("restore NAT: %q", back)
	}
}

func TestDistros(t *testing.T) {
	u16 := func(s string) []byte {
		var b []byte
		for _, r := range s {
			b = append(b, byte(r), byte(r>>8))
		}
		return b
	}
	for _, out := range [][]byte{[]byte("Ubuntu\r\nBenchBox\r\n"), u16("Ubuntu\r\nBenchBox\r\n"), append([]byte{0xff, 0xfe}, u16("docker-desktop\r\nbenchbox\r\n")...)} {
		n := Distros(out)
		if !Has(n, "BenchBox") || len(n) != 2 {
			t.Errorf("Distros(%q) = %q", out, n)
		}
	}
	if Has(Distros([]byte("Ubuntu\n")), "BenchBox") {
		t.Error("found BenchBox where there is none")
	}
	if !strings.Contains(LinuxSetup, "systemd=true") {
		t.Error("setup script lost systemd")
	}
}
