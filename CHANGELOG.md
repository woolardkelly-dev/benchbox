# Changelog

## 1.1.1 (2026-12-12)

- The dashboard shows when your settings were last backed up, and how many backups are kept. It turns yellow if there are none yet, or if the newest is more than 30 days old.

Update with `sudo benchbox upgrade`.

## 1.1.0 (2026-12-12)

The first public version of BenchBox, as published on kellysworkbench.com/benchbox.html on 2026-12-12.

**Install on Linux**

    curl -fsSL https://kellysworkbench.com/benchbox/install.sh | sudo bash

**Install on Windows 10 (2004 or newer) or Windows 11**

Download BenchBoxSetup.exe below and run it.

**What's in it**

- Sonarr, Radarr, Lidarr, Prowlarr, Byparr, Bazarr, Seerr, qBittorrent and SABnzbd, wired together
- Gluetun VPN with a kill switch, using any supported provider or your own WireGuard or OpenVPN file
- Jellyfin, plus optional Immich, Vaultwarden, Pi-hole and Tailscale
- A dashboard on port 8888, backups before updates, update alerts and an uninstall command

**Files**

- benchbox.tar.gz: the app files install.sh downloads
- BenchBoxSetup.exe: the Windows setup and tray app
- install.sh: the Linux installer
