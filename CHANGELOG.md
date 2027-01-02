# Changelog

## 1.4.0 (2027-01-01)

Mining apps, and four more home apps. Each is a setup question, and each can be turned on later with `benchbox enable <app>`.

Mining:

- **MinerSentinel:** watches your Bitaxe, NerdQAxe, NMAxe and Avalon miners on one page: hashrate, heat, power and best share, with history. Setup asks for your miners' addresses and adds them for you. Signs in with your BenchBox login. If you use `benchbox notify`, its alerts go to the same phone topic. Page on port 3080.
- **Solo pool:** your own Bitcoin Cash solo pool (ckpool) with its own Bitcoin Cash Node, so your miners mine to you and not to someone else's pool. A block one of them finds pays your address in full, with no pool fee. Miners connect on port 3333, with your Bitcoin Cash address (the legacy kind, starting with 1) as the user. The node keeps only the newest 10 GB of blocks, so it needs about 30 GB. The first time it reads the whole chain to catch up, which takes a day or more. BenchBox builds ckpool on your computer from a pinned version of its source.

Home:

- **Paperless-ngx:** files your scanned paperwork and reads every page, so you can search it. Drop scans in the Paperless/Inbox folder. Signs in with your BenchBox login. Page on port 8010.
- **Stirling PDF:** PDF tools in the browser: merge, split, sign, shrink and convert. Signs in with your BenchBox login. Page on port 8070.
- **RomM:** your retro game library with box art, playable in the browser. Games go in Games/roms, one folder per system. Signs in with your BenchBox login. Page on port 8095.
- **Dozzle:** every app's log, live in the browser, for when something goes wrong. Signs in with your BenchBox login. Page on port 9999.

The dashboard has a new Mine row: how many miners are up and their total hashrate, and how far the pool's node has caught up with the miners connected to it. The other four have boxes too.

Also fixed: the update check stopped with an error if an app you'd just turned on hadn't downloaded yet.

Update with `benchbox upgrade`. Already installed? Turn them on with, for example, `benchbox enable minersentinel`.
On Windows, download BenchBoxSetup.exe again and run it. It keeps your settings and opens the new ports to phones, TVs, miners and other devices in the house (Windows 11).

## 1.3.1 (2026-12-28)

Fixes the Windows setup on the newest WSL.

- **Windows setup:** it stopped at step 2 with `usermod: user '' does not exist` on WSL 3.0.5 and newer. Setup now runs its commands inside BenchBox's Linux the way newer WSL expects. The tray icon's terminal buttons get the same fix. If setup stopped for you, download the new BenchBoxSetup.exe and run it. It carries on where it stopped.
- **Linux installs:** nothing changed. `benchbox upgrade` only brings the version number up to date.

## 1.3.0 (2026-12-25)

Two new apps you can add. Each is a setup question, and each can be turned on later with `benchbox enable <app>`.

- **Navidrome:** plays your music on your phone and in the browser, like your own Spotify. It plays the Music folder, so whatever Lidarr finds shows up there. Signs in with your BenchBox login. Page on port 4533.
- **Kavita:** reads ebooks, comics and manga in the browser. It comes with Books and Comics libraries, in folders of those names in your media folder. Signs in with your BenchBox login. Page on port 5000.

Both have a box on the dashboard (songs for Navidrome, series and files for Kavita), and their settings are in every backup.

Also new: buttons on the dashboard, so you don't have to type commands. Under **Manage BenchBox** there's Update apps, Upgrade BenchBox, Back up now, Restore and Status. Each asks for your BenchBox password (the one `benchbox logins` shows), then runs and shows what it prints.

Update with `benchbox upgrade`. Already installed? Turn them on with `benchbox enable navidrome` or `benchbox enable kavita`.
On Windows, download BenchBoxSetup.exe again and run it. It keeps your settings and opens the two new ports to phones, TVs and other devices in the house (Windows 11).

## 1.2.0 (2026-12-12)

Seven new apps you can add. Each is a setup question, and each can be turned on later with `benchbox enable <app>`.

- **Unpackerr:** unzips downloads that come packed in .rar files, so Sonarr, Radarr and Lidarr can import them. Wired automatically.
- **Recyclarr:** sets Sonarr and Radarr's quality settings from the TRaSH Guides and keeps them current every night. Wired automatically. Page on port 7982.
- **Cleanuparr:** clears stuck, slow and fake downloads. Page on port 11011; you add Sonarr, Radarr and qBittorrent there once.
- **Audiobookshelf:** audiobooks and podcasts, with phone apps. Page on port 13378.
- **Nextcloud:** your own cloud for files, calendars and contacts, signed in with your BenchBox login. Page on port 8090.
- **Home Assistant:** runs your smart home devices. Page on port 8123.
- **Uptime Kuma:** tells you when an app or website goes down. Page on port 3001.

Also new: `benchbox keys` shows the keys for Sonarr, Radarr, Lidarr and Prowlarr, and the dashboard has a box for each new app.

Update with `benchbox upgrade`. Already installed? Turn on the new apps with, for example, `benchbox enable unpackerr`.
On Windows, download BenchBoxSetup.exe again and run it. It keeps your settings and opens the new apps to phones, TVs and other devices in the house (Windows 11).

## 1.1.1 (2026-12-12)

- The dashboard shows when your settings were last backed up, and how many backups are kept. It turns yellow if there are none yet, or if the newest is more than 30 days old.

Update with `benchbox upgrade`.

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
