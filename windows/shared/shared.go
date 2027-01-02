// Package shared holds what the BenchBox setup and tray apps both use, kept free of Windows calls so it can be tested anywhere.
package shared

import (
	"regexp"
	"strings"
)

const (
	Distro    = "BenchBox"                           // the name of BenchBox's own Linux inside Windows
	LinuxUser = "benchbox"                           // its everyday user, uid 1000
	Dashboard = "http://localhost:8888"              // the dashboard, from this PC
	Site      = "https://kellysworkbench.com/benchbox"
	Home      = "https://kellysworkbench.com"
	Version   = "1.4.0"
)

// WSL's own id for its Linux, used by the Hyper-V firewall rules.
const WSLCreatorID = "{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}"

// Ports other devices in the house open. Pi-hole also answers DNS on 53.
var TCPPorts = []int{8888, 8096, 8989, 7878, 8686, 9696, 6767, 5055, 8080, 8085, 2283, 8443, 8053, 53, 7982, 11011, 13378, 8090, 8123, 3001, 4533, 5000, 8010, 8070, 8095, 9999, 3080, 3333}
var UDPPorts = []int{53}

var keyRe = regexp.MustCompile(`^\s*([A-Za-z0-9_.]+)\s*=\s*(.*?)\s*$`)

// SetWSLConfig sets key=value in the [wsl2] section of a .wslconfig file and leaves every other line as it was.
// It returns the new text, the value the key had before ("" if none) and whether anything changed.
func SetWSLConfig(text, key, value string) (string, string, bool) {
	nl := "\n"
	if strings.Contains(text, "\r\n") {
		nl = "\r\n"
	}
	lines := strings.Split(strings.ReplaceAll(text, "\r\n", "\n"), "\n")
	section, inWSL2, wsl2At, old, found := "", false, -1, "", false
	for i, l := range lines {
		t := strings.TrimSpace(l)
		if strings.HasPrefix(t, "[") && strings.HasSuffix(t, "]") {
			section = strings.ToLower(strings.TrimSpace(t[1 : len(t)-1]))
			inWSL2 = section == "wsl2"
			if inWSL2 && wsl2At < 0 {
				wsl2At = i
			}
			continue
		}
		if m := keyRe.FindStringSubmatch(l); m != nil && inWSL2 && strings.EqualFold(m[1], key) && !strings.HasPrefix(t, "#") {
			old, found = strings.Trim(m[2], `"`), true
			if strings.EqualFold(old, value) {
				return text, old, false
			}
			lines[i] = key + "=" + value
		}
	}
	if !found {
		if wsl2At >= 0 {
			lines = append(lines[:wsl2At+1], append([]string{key + "=" + value}, lines[wsl2At+1:]...)...)
		} else {
			for len(lines) > 0 && strings.TrimSpace(lines[len(lines)-1]) == "" {
				lines = lines[:len(lines)-1]
			}
			if len(lines) > 0 {
				lines = append(lines, "")
			}
			lines = append(lines, "[wsl2]", key+"="+value)
		}
	}
	out := strings.Join(lines, nl)
	if !strings.HasSuffix(out, nl) {
		out += nl
	}
	return out, old, true
}

// UnsetWSLConfig puts a key back the way it was before SetWSLConfig: to old, or removed when old is "".
func UnsetWSLConfig(text, key, old string) string {
	nl := "\n"
	if strings.Contains(text, "\r\n") {
		nl = "\r\n"
	}
	lines := strings.Split(strings.ReplaceAll(text, "\r\n", "\n"), "\n")
	out, inWSL2 := []string{}, false
	for _, l := range lines {
		t := strings.TrimSpace(l)
		if strings.HasPrefix(t, "[") && strings.HasSuffix(t, "]") {
			inWSL2 = strings.EqualFold(strings.TrimSpace(t[1:len(t)-1]), "wsl2")
		} else if m := keyRe.FindStringSubmatch(l); m != nil && inWSL2 && strings.EqualFold(m[1], key) {
			if old == "" {
				continue
			}
			l = key + "=" + old
		}
		out = append(out, l)
	}
	return strings.Join(out, nl)
}

// Distros reads the names in `wsl --list --quiet` output, which is UTF-16 unless WSL_UTF8=1 is set.
func Distros(out []byte) []string {
	s := string(out)
	if len(out) >= 2 && (out[1] == 0 || (out[0] == 0xff && out[1] == 0xfe)) { // UTF-16LE
		b := make([]rune, 0, len(out)/2)
		for i := 0; i+1 < len(out); i += 2 {
			b = append(b, rune(out[i])|rune(out[i+1])<<8)
		}
		s = string(b)
	}
	var names []string
	for _, l := range strings.Split(s, "\n") {
		l = strings.Trim(l, "\r \t\ufeff\x00")
		if l != "" {
			names = append(names, l)
		}
	}
	return names
}

// Has reports whether a distro of that name is installed (WSL names ignore case).
func Has(names []string, name string) bool {
	for _, n := range names {
		if strings.EqualFold(n, name) {
			return true
		}
	}
	return false
}

// LinuxSetup is run as root inside BenchBox's Linux once, before BenchBox itself is installed.
// It makes the everyday user, lets it use sudo without a password, and turns on what Docker needs.
const LinuxSetup = `set -e
u=$(getent passwd 1000 | cut -d: -f1)
if [ -z "$u" ]; then useradd -m -u 1000 -s /bin/bash -G sudo benchbox; u=benchbox; fi
usermod -aG sudo "$u"
echo "$u ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/benchbox
chmod 440 /etc/sudoers.d/benchbox
cat > /etc/wsl.conf <<CONF
# Written by BenchBox setup
[boot]
systemd=true

[user]
default=$u

[automount]
# Windows drives show up under /mnt, owned by $u, so the apps can add to your media folders
options="metadata,uid=1000,gid=1000,umask=022"

[network]
hostname=benchbox
CONF
echo "$u"
`
