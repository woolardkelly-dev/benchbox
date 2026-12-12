// BenchBoxSetup.exe sets BenchBox up on a Windows PC.
//
// BenchBox runs in its own copy of Ubuntu inside Windows' built-in Linux (WSL), named BenchBox, so it
// never touches any Linux the person already has. Setup turns WSL on if needed, makes that Linux, runs
// the same installer the Linux version uses, and adds shortcuts, a tray icon and an uninstaller.
//
// Run it with no arguments to install or update, or with /uninstall to remove BenchBox.
package main

import (
	"bufio"
	_ "embed"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"syscall"
	"time"

	"benchbox/windows/shared"

	"golang.org/x/sys/windows"
	"golang.org/x/sys/windows/registry"
)

//go:embed BenchBox.exe
var trayExe []byte

//go:embed benchbox.ico
var icon []byte

const uninstallKey = `Software\Microsoft\Windows\CurrentVersion\Uninstall\BenchBox`

var (
	root     = `C:\BenchBox`                    // BenchBox's programs, its Linux and, by default, the media folder
	linuxDir = filepath.Join(root, "Linux")     // where Windows keeps BenchBox's Linux disk
	site     = env("BENCHBOX_URL", shared.Site) // where install.sh comes from
	in       = bufio.NewReader(os.Stdin)
)

func env(k, d string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return d
}

func main() {
	os.Setenv("WSL_UTF8", "1") // plain text from wsl.exe instead of UTF-16
	fmt.Printf("\nBenchBox setup %s, from Kelly's Workbench (kellysworkbench.com)\n\n", shared.Version)
	var err error
	switch arg := strings.ToLower(strings.Join(os.Args[1:], " ")); {
	case strings.Contains(arg, "uninstall"):
		err = uninstall()
	default:
		err = install(strings.Contains(arg, "resume"))
	}
	if err != nil {
		fmt.Printf("\n%v\n", err)
		fmt.Println("\nIf you get stuck, the guide at kellysworkbench.com/benchbox has help for each step.")
	}
	pause()
	if err != nil {
		os.Exit(1)
	}
}

func pause() {
	fmt.Print("\nPress Enter to close this window.")
	in.ReadString('\n')
}

func yes(q string, def bool) bool {
	d := "y/N"
	if def {
		d = "Y/n"
	}
	fmt.Printf("%s %s: ", q, d)
	a, _ := in.ReadString('\n')
	a = strings.ToLower(strings.TrimSpace(a))
	if a == "" {
		return def
	}
	return strings.HasPrefix(a, "y")
}

func step(s string) { fmt.Printf("\n== %s\n", s) }

// wsl runs wsl.exe in this window, so its questions and progress show.
func wsl(args ...string) error {
	c := exec.Command("wsl.exe", args...)
	c.Stdin, c.Stdout, c.Stderr = os.Stdin, os.Stdout, os.Stderr
	return c.Run()
}

// wslOut runs wsl.exe quietly and returns what it printed.
func wslOut(args ...string) (string, error) {
	out, err := exec.Command("wsl.exe", args...).CombinedOutput()
	return string(out), err
}

func powershell(script string, envs ...string) error {
	c := exec.Command("powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script)
	c.Env = append(os.Environ(), envs...)
	out, err := c.CombinedOutput()
	if err != nil {
		return fmt.Errorf("%v: %s", err, strings.TrimSpace(string(out)))
	}
	return nil
}

func build() uint32 { return windows.RtlGetVersion().BuildNumber }

func install(resume bool) error {
	b := build()
	if b < 19041 {
		return errors.New("BenchBox needs Windows 10 version 2004 or newer, or Windows 11. Run Windows Update, then try again.")
	}
	if resume {
		exec.Command("schtasks.exe", "/Delete", "/TN", "BenchBox setup", "/F").Run()
	}
	mirrored := b >= 22621 // Windows 11 22H2 and newer can share the PC's network address with Linux
	if !mirrored {
		fmt.Println("This PC has Windows 10. BenchBox works, but only on this PC and through Tailscale.")
		fmt.Println("Phones and TVs at home can reach it once the PC has Windows 11.")
		if !yes("Keep going?", true) {
			return nil
		}
	}
	if err := os.MkdirAll(root, 0o755); err != nil {
		return fmt.Errorf("couldn't make %s: %v", root, err)
	}
	self, _ := os.Executable()
	setupExe := filepath.Join(root, "BenchBoxSetup.exe")
	if !strings.EqualFold(self, setupExe) {
		copyFile(self, setupExe)
	}

	step("1 of 6: Windows' built-in Linux (WSL)")
	if _, err := wslOut("--version"); err != nil {
		fmt.Println("Turning on WSL. Windows downloads it, which can take a few minutes.")
		if err := wsl("--install", "--no-distribution"); err != nil {
			return errors.New("Windows couldn't turn on WSL. Check that the PC is online, then run setup again.")
		}
		{ // the Windows parts of WSL only work after a restart
			exec.Command("schtasks.exe", "/Create", "/TN", "BenchBox setup", "/TR", `"`+setupExe+`" /resume`,
				"/SC", "ONLOGON", "/RL", "HIGHEST", "/IT", "/F").Run()
			fmt.Println("\nWindows needs to restart to finish turning on WSL.")
			fmt.Println("Setup opens again by itself after you sign back in.")
			if yes("Restart now?", true) {
				exec.Command("shutdown.exe", "/r", "/t", "5", "/c", "Restarting to finish BenchBox setup").Run()
			}
			return nil
		}
	}
	fmt.Println("Updating WSL to the newest version.")
	if err := wsl("--update"); err != nil {
		fmt.Println("WSL couldn't update just now. Setup will keep going with the version you have.")
	}

	step("2 of 6: BenchBox's own Linux")
	list, _ := exec.Command("wsl.exe", "--list", "--quiet").Output()
	fresh := !shared.Has(shared.Distros(list), shared.Distro)
	if fresh {
		fmt.Printf("Downloading Ubuntu and setting it up as %q in %s.\n", shared.Distro, linuxDir)
		fmt.Println("It's separate from any other Linux on this PC.")
		if err := wsl("--install", "Ubuntu-24.04", "--name", shared.Distro, "--location", linuxDir, "--no-launch"); err != nil {
			return errors.New("Ubuntu didn't install. If the message above mentions virtualization, turn on\n" +
				"virtualization in your PC's BIOS or UEFI settings (often called Intel VT-x, AMD-V or SVM), then run setup again.")
		}
	} else {
		fmt.Println("BenchBox's Linux is already here, so setup will update BenchBox and keep your settings.")
		exec.Command("taskkill.exe", "/IM", "BenchBox.exe", "/F").Run() // the tray app is replaced below
	}
	user, err := wslOut("-d", shared.Distro, "-u", "root", "--", "sh", "-c", shared.LinuxSetup)
	if err != nil {
		return fmt.Errorf("couldn't prepare BenchBox's Linux: %s", strings.TrimSpace(user))
	}
	user = lastLine(user)
	skipFirstRun()

	step("3 of 6: Letting phones and TVs at home reach BenchBox")
	restartAll := false
	if mirrored {
		restartAll = mirror()
		if err := firewall(); err != nil {
			fmt.Printf("Couldn't add the firewall rule (%v).\nThis PC still reaches BenchBox. Other devices may not.\n", err)
		}
	}
	if restartAll {
		fmt.Println("Restarting WSL once so the change takes effect. Any other Linux running on this PC restarts too.")
		wsl("--shutdown")
	} else {
		wsl("--terminate", shared.Distro) // starts again with systemd on, which Docker needs
	}

	step("4 of 6: Tray icon and shortcuts")
	trayPath := filepath.Join(root, "BenchBox.exe")
	if err := os.WriteFile(trayPath, trayExe, 0o755); err != nil {
		return fmt.Errorf("couldn't save %s: %v", trayPath, err)
	}
	iconPath := filepath.Join(root, "benchbox.ico")
	os.WriteFile(iconPath, icon, 0o644)
	if err := shortcuts(trayPath, setupExe, iconPath, user); err != nil {
		fmt.Printf("Some shortcuts couldn't be made (%v). BenchBox still works.\n", err)
	}
	register(setupExe, iconPath)
	exec.Command("explorer.exe", trayPath).Run() // through Explorer, so the tray runs as you and not as admin

	step("5 of 6: BenchBox")
	if fresh {
		fmt.Println("First Docker installs. It may say it recommends Docker Desktop and pause for 20 seconds.")
		fmt.Println("That's fine; BenchBox uses its own.")
		fmt.Println("Then BenchBox asks a few questions. Your media folder can be any Windows folder, like D:\\Media.")
		fmt.Printf("If you're starting fresh, press Enter at the folder question to use %s\\Media.\n\n", root)
	}
	cmd := fmt.Sprintf("curl -fsSL %s/install.sh | sudo BENCHBOX_URL=%s bash", site, site)
	if err := wsl("-d", shared.Distro, "-u", user, "--cd", "~", "--", "bash", "-c", cmd); err != nil {
		return errors.New("BenchBox setup stopped before it finished. Run BenchBoxSetup again to pick up where it left off.\n" +
			"Your answers are kept.")
	}

	step("6 of 6: Opening the dashboard")
	for i := 0; i < 60 && !up(); i++ {
		time.Sleep(2 * time.Second)
	}
	exec.Command("rundll32.exe", "url.dll,FileProtocolHandler", shared.Dashboard).Start()
	fmt.Println("\nBenchBox is installed.")
	fmt.Println("  Open it any time from the BenchBox icon on your desktop or in the Start menu.")
	fmt.Println("  The BenchBox icon by the clock keeps it running while you're signed in to Windows.")
	if mirrored {
		fmt.Println("  Phones and TVs at home use this PC's address, shown in the logins above.")
	}
	fmt.Println("  To remove it: Settings, Apps, Installed apps, BenchBox, Uninstall.")
	return nil
}

func up() bool {
	c := http.Client{Timeout: 3 * time.Second}
	r, err := c.Get(shared.Dashboard + "/health")
	if err != nil {
		return false
	}
	r.Body.Close()
	return r.StatusCode == 200
}

func lastLine(s string) string {
	l := strings.Fields(strings.TrimSpace(s))
	if len(l) == 0 {
		return shared.LinuxUser
	}
	return l[len(l)-1]
}

func copyFile(from, to string) error {
	b, err := os.ReadFile(from)
	if err != nil {
		return err
	}
	return os.WriteFile(to, b, 0o755)
}

// lxss finds BenchBox's entry in WSL's list of Linux installs.
func lxss() (registry.Key, bool) {
	base, err := registry.OpenKey(registry.CURRENT_USER, `Software\Microsoft\Windows\CurrentVersion\Lxss`, registry.READ)
	if err != nil {
		return 0, false
	}
	defer base.Close()
	ids, _ := base.ReadSubKeyNames(-1)
	for _, id := range ids {
		k, err := registry.OpenKey(base, id, registry.READ|registry.SET_VALUE)
		if err != nil {
			continue
		}
		if n, _, _ := k.GetStringValue("DistributionName"); strings.EqualFold(n, shared.Distro) {
			return k, true
		}
		k.Close()
	}
	return 0, false
}

// skipFirstRun stops Ubuntu asking for a new username the first time its terminal opens; setup made the user already.
func skipFirstRun() {
	if k, ok := lxss(); ok {
		k.SetDWordValue("DefaultUid", 1000)
		k.SetDWordValue("RunOOBE", 0)
		k.Close()
	}
}

// mirror shares the PC's network address with Linux, so devices at home reach BenchBox at the PC's own address.
// It returns true when WSL has to restart for the change to work.
func mirror() bool {
	home, _ := os.UserHomeDir()
	p := filepath.Join(home, ".wslconfig")
	b, _ := os.ReadFile(p)
	text, old, changed := shared.SetWSLConfig(string(b), "networkingMode", "mirrored")
	if !changed {
		fmt.Println("Network sharing is already on.")
		return false
	}
	if len(b) > 0 {
		os.WriteFile(p+".before-benchbox", b, 0o644)
	}
	if err := os.WriteFile(p, []byte(text), 0o644); err != nil {
		fmt.Printf("Couldn't turn on network sharing (%v). This PC still reaches BenchBox.\n", err)
		return false
	}
	if k, _, err := registry.CreateKey(registry.CURRENT_USER, uninstallKey, registry.SET_VALUE); err == nil {
		k.SetStringValue("BenchBoxSetNetworking", "1")
		k.SetStringValue("BenchBoxNetworkingBefore", old)
		k.Close()
	}
	fmt.Println("Turned on network sharing for WSL.")
	return true
}

// firewall opens only BenchBox's ports to WSL, for devices on the home network.
func firewall() error {
	ports := func(p []int) string {
		s := make([]string, len(p))
		for i, n := range p {
			s[i] = strconv.Itoa(n)
		}
		return strings.Join(s, ",")
	}
	return powershell(fmt.Sprintf(`$ErrorActionPreference = 'Stop'
Get-NetFirewallHyperVRule -Name 'BenchBox-*' -ErrorAction SilentlyContinue | Remove-NetFirewallHyperVRule
New-NetFirewallHyperVRule -Name 'BenchBox-TCP' -DisplayName 'BenchBox apps' -Direction Inbound -VMCreatorId '%[1]s' -Protocol TCP -LocalPorts %[2]s -Action Allow | Out-Null
New-NetFirewallHyperVRule -Name 'BenchBox-UDP' -DisplayName 'BenchBox Pi-hole' -Direction Inbound -VMCreatorId '%[1]s' -Protocol UDP -LocalPorts %[3]s -Action Allow | Out-Null`,
		shared.WSLCreatorID, ports(shared.TCPPorts), ports(shared.UDPPorts)))
}

type link struct {
	Path   string `json:"path"`
	Target string `json:"target"`
	Args   string `json:"args"`
	Icon   string `json:"icon"`
	Desc   string `json:"desc"`
}

func folders() (programs, startup, desktop string) {
	programs, _ = windows.KnownFolderPath(windows.FOLDERID_Programs, 0)
	startup, _ = windows.KnownFolderPath(windows.FOLDERID_Startup, 0)
	desktop, _ = windows.KnownFolderPath(windows.FOLDERID_Desktop, 0)
	return
}

func shortcuts(tray, setup, ico, user string) error {
	programs, startup, desktop := folders()
	menu := filepath.Join(programs, "BenchBox")
	wslExe := filepath.Join(os.Getenv("SystemRoot"), "System32", "wsl.exe")
	links := []link{
		{filepath.Join(menu, "BenchBox.lnk"), tray, "", ico, "Open the BenchBox dashboard"},
		{filepath.Join(menu, "BenchBox terminal.lnk"), wslExe, "-d " + shared.Distro + " -u " + user + " --cd ~", ico, "Type benchbox commands"},
		{filepath.Join(menu, "Uninstall BenchBox.lnk"), setup, "/uninstall", ico, "Remove BenchBox"},
		{filepath.Join(startup, "BenchBox.lnk"), tray, "/background", ico, "Starts BenchBox when you sign in"},
		{filepath.Join(desktop, "BenchBox.lnk"), tray, "", ico, "Open the BenchBox dashboard"},
	}
	j, _ := json.Marshal(links)
	return powershell(`$ErrorActionPreference = 'Stop'
$s = New-Object -ComObject WScript.Shell
foreach ($l in (ConvertFrom-Json $env:BB_LINKS)) {
  New-Item -ItemType Directory -Force -Path (Split-Path $l.path) | Out-Null
  $k = $s.CreateShortcut($l.path)
  $k.TargetPath = $l.target; $k.Arguments = $l.args; $k.IconLocation = $l.icon; $k.Description = $l.desc
  $k.WorkingDirectory = Split-Path $l.target
  $k.Save()
}`, "BB_LINKS="+string(j))
}

// register lists BenchBox in Settings, Apps, so it can be removed like any other app.
func register(setup, ico string) {
	k, _, err := registry.CreateKey(registry.CURRENT_USER, uninstallKey, registry.SET_VALUE)
	if err != nil {
		return
	}
	defer k.Close()
	k.SetStringValue("DisplayName", "BenchBox")
	k.SetStringValue("DisplayVersion", shared.Version)
	k.SetStringValue("Publisher", "Kelly's Workbench")
	k.SetStringValue("URLInfoAbout", shared.Home)
	k.SetStringValue("DisplayIcon", ico)
	k.SetStringValue("InstallLocation", root)
	k.SetStringValue("UninstallString", `"`+setup+`" /uninstall`)
	k.SetDWordValue("NoModify", 1)
	k.SetDWordValue("NoRepair", 1)
}

func uninstall() error {
	list, _ := exec.Command("wsl.exe", "--list", "--quiet").Output()
	have := shared.Has(shared.Distros(list), shared.Distro)
	fmt.Println("This removes BenchBox, its apps and their settings from this PC.")
	fmt.Println("Your movies, shows, music and photos stay where they are.")
	if !yes("Remove BenchBox?", false) {
		fmt.Println("Nothing was changed.")
		return nil
	}
	exec.Command("taskkill.exe", "/IM", "BenchBox.exe", "/F").Run()
	if have {
		if yes(fmt.Sprintf("Keep a copy of the apps' settings in %s, in case you install again?", root), true) {
			name := "benchbox-settings-" + time.Now().Format("2006-01-02") + ".tar.gz"
			out, err := wslOut("-d", shared.Distro, "-u", "root", "--", "sh", "-c",
				"tar -czf /mnt/c/BenchBox/"+name+" --exclude=benchbox/backups -C /opt benchbox")
			if err != nil {
				fmt.Printf("Couldn't save the copy (%s). Stopping, so nothing is lost.\n", strings.TrimSpace(out))
				return errors.New("BenchBox wasn't removed.")
			}
			fmt.Printf("Saved %s\\%s. It holds your logins and VPN settings, so keep it private.\n", root, name)
		}
		wsl("--terminate", shared.Distro)
		if err := wsl("--unregister", shared.Distro); err != nil {
			return errors.New("Windows couldn't remove BenchBox's Linux. Restart the PC and run the uninstaller again.")
		}
	}
	programs, startup, desktop := folders()
	os.RemoveAll(filepath.Join(programs, "BenchBox"))
	os.Remove(filepath.Join(startup, "BenchBox.lnk"))
	os.Remove(filepath.Join(desktop, "BenchBox.lnk"))
	powershell(`Get-NetFirewallHyperVRule -Name 'BenchBox-*' -ErrorAction SilentlyContinue | Remove-NetFirewallHyperVRule`)
	exec.Command("schtasks.exe", "/Delete", "/TN", "BenchBox setup", "/F").Run()
	if k, err := registry.OpenKey(registry.CURRENT_USER, uninstallKey, registry.READ); err == nil {
		set, _, _ := k.GetStringValue("BenchBoxSetNetworking")
		before, _, _ := k.GetStringValue("BenchBoxNetworkingBefore")
		k.Close()
		if set == "1" { // put WSL networking back the way it was before BenchBox
			home, _ := os.UserHomeDir()
			p := filepath.Join(home, ".wslconfig")
			if b, err := os.ReadFile(p); err == nil {
				os.WriteFile(p, []byte(shared.UnsetWSLConfig(string(b), "networkingMode", before)), 0o644)
			}
		}
	}
	registry.DeleteKey(registry.CURRENT_USER, uninstallKey)
	os.Remove(filepath.Join(root, "BenchBox.exe"))
	os.Remove(filepath.Join(root, "benchbox.ico"))
	os.Remove(linuxDir) // only if it's empty
	self, _ := os.Executable()
	if strings.EqualFold(filepath.Dir(self), root) { // a program can't delete itself while running, so this waits a moment
		c := exec.Command("cmd.exe", "/c", "ping -n 4 127.0.0.1 >nul & del \""+self+"\"")
		c.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000}
		c.Start()
	}
	fmt.Println("\nBenchBox is removed.")
	fmt.Printf("Anything you keep in %s, like your media and the settings copy, is still there.\n", root)
	fmt.Println("To install it again, download BenchBoxSetup from kellysworkbench.com/benchbox.")
	return nil
}
