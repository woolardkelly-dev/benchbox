// BenchBox.exe is the BenchBox icon by the Windows clock. It keeps BenchBox's Linux running while you're
// signed in (Windows stops it otherwise), shows whether BenchBox is up, and opens the dashboard.
//
// Run with /background (as the Startup shortcut does) to start without opening the dashboard.
package main

import (
	_ "embed"
	"encoding/json"
	"net/http"
	"os"
	"os/exec"
	"strconv"
	"strings"
	"sync/atomic"
	"syscall"
	"time"
	"unsafe"

	"benchbox/windows/shared"

	"fyne.io/systray"
	"golang.org/x/sys/windows"
)

//go:embed benchbox.ico
var icon []byte

const noWindow = 0x08000000 // CREATE_NO_WINDOW
const newConsole = 0x00000010

var quitting atomic.Bool

func main() {
	background := len(os.Args) > 1 && strings.EqualFold(os.Args[1], "/background")
	name, _ := windows.UTF16PtrFromString(`Local\BenchBoxTray`)
	if _, err := windows.CreateMutex(nil, false, name); err == windows.ERROR_ALREADY_EXISTS {
		if !background { // BenchBox is already running, so just open the dashboard
			open(shared.Dashboard)
		}
		return
	}
	os.Setenv("WSL_UTF8", "1")
	go keepAlive()
	if !background {
		go func() { // open the dashboard once it answers
			for i := 0; i < 90 && !quitting.Load(); i++ {
				if ok, _ := status(); ok {
					open(shared.Dashboard)
					return
				}
				time.Sleep(2 * time.Second)
			}
			message("BenchBox is taking a while to start. Try again from the BenchBox icon by the clock in a minute.")
		}()
	}
	systray.Run(ready, func() {})
}

// keepAlive holds BenchBox's Linux open; Windows shuts a Linux down a few seconds after nothing uses it.
func keepAlive() {
	for !quitting.Load() {
		c := exec.Command("wsl.exe", "-d", shared.Distro, "-u", "root", "--exec", "/bin/sleep", "infinity")
		c.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: noWindow}
		c.Run()
		time.Sleep(10 * time.Second) // it stopped (Windows restarted WSL, or an update); start it again
	}
}

func ready() {
	systray.SetIcon(icon)
	systray.SetTitle("BenchBox")
	systray.SetTooltip("BenchBox: starting")
	state := systray.AddMenuItem("Starting...", "")
	state.Disable()
	systray.AddSeparator()
	dash := systray.AddMenuItem("Open dashboard", "Open BenchBox in your browser")
	upd := systray.AddMenuItem("Install updates", "Back up, then update the apps")
	upd.Hide()
	term := systray.AddMenuItem("Open BenchBox terminal", "For benchbox commands")
	systray.AddSeparator()
	site := systray.AddMenuItem("Kelly's Workbench", "kellysworkbench.com")
	stop := systray.AddMenuItem("Stop BenchBox", "Stops the apps until you open BenchBox again")

	go func() {
		for !quitting.Load() {
			ok, n := status()
			switch {
			case ok && n > 0:
				state.SetTitle("Running, updates ready")
				systray.SetTooltip("BenchBox: running, updates ready")
				upd.SetTitle("Install updates (" + strconv.Itoa(n) + ")")
				upd.Show()
			case ok:
				state.SetTitle("Running")
				systray.SetTooltip("BenchBox: running")
				upd.Hide()
			default:
				state.SetTitle("Starting...")
				systray.SetTooltip("BenchBox: starting")
				upd.Hide()
			}
			time.Sleep(time.Minute)
		}
	}()
	for {
		select {
		case <-dash.ClickedCh:
			open(shared.Dashboard)
		case <-upd.ClickedCh:
			terminal("sudo benchbox update; echo; read -p 'Done. Press Enter to close.'")
		case <-term.ClickedCh:
			terminal("")
		case <-site.ClickedCh:
			open(shared.Home)
		case <-stop.ClickedCh:
			if !confirm("Stop BenchBox? Your apps stop until you open BenchBox again, or sign in to Windows again.") {
				continue
			}
			quitting.Store(true)
			c := exec.Command("wsl.exe", "--terminate", shared.Distro)
			c.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: noWindow}
			c.Run()
			systray.Quit()
			return
		}
	}
}

// status says whether the dashboard answers, and how many updates are ready.
func status() (bool, int) {
	c := http.Client{Timeout: 5 * time.Second}
	r, err := c.Get(shared.Dashboard + "/api/status")
	if err != nil {
		return false, 0
	}
	defer r.Body.Close()
	var s struct {
		Updates *struct {
			Apps     []string `json:"apps"`
			BenchBox string   `json:"benchbox"`
		} `json:"updates"`
	}
	if r.StatusCode != 200 || json.NewDecoder(r.Body).Decode(&s) != nil {
		return r.StatusCode == 200, 0
	}
	if s.Updates == nil {
		return true, 0
	}
	return true, len(s.Updates.Apps)
}

func terminal(cmd string) {
	args := []string{"-d", shared.Distro, "--cd", "~"} // as BenchBox's everyday user
	if cmd != "" {
		args = append(args, "--exec", "bash", "-c", cmd)
	}
	c := exec.Command("wsl.exe", args...)
	c.SysProcAttr = &syscall.SysProcAttr{CreationFlags: newConsole}
	c.Start()
}

func open(url string) {
	c := exec.Command("rundll32.exe", "url.dll,FileProtocolHandler", url)
	c.SysProcAttr = &syscall.SysProcAttr{HideWindow: true}
	c.Start()
}

var user32 = windows.NewLazySystemDLL("user32.dll")
var messageBox = user32.NewProc("MessageBoxW")

func box(text string, flags uintptr) uintptr {
	t, _ := windows.UTF16PtrFromString(text)
	c, _ := windows.UTF16PtrFromString("BenchBox")
	r, _, _ := messageBox.Call(0, uintptr(unsafe.Pointer(t)), uintptr(unsafe.Pointer(c)), flags)
	return r
}

func message(text string) { box(text, 0x40) } // MB_ICONINFORMATION

func confirm(text string) bool { return box(text, 0x4|0x20) == 6 } // MB_YESNO | MB_ICONQUESTION, IDYES
