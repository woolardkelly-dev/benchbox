# BenchBox

A one-command media stack from Kelly's Workbench. It installs the arr apps in containers and wires them together, SparkBox-style.

![The BenchBox dashboard on a fresh install: server health, the VPN connected with its port open, and a status box for every app](docs/dashboard.jpg)

## Install (for anyone)

    curl -fsSL https://kellysworkbench.com/benchbox/install.sh | sudo bash

Needs a Linux machine. Docker is installed if it's missing. Setup asks for a media folder (default /srv/media), a login name, your VPN details and which optional apps you want.

**Already have movies and shows?** Answer y when setup asks, and type the folder that holds them (like /mnt/media). BenchBox lists its folders and guesses which is Movies, TV and Music, even with names like Films or TV Shows; press Enter or type the right name. Your files are used where they are: nothing is moved, renamed or deleted, and Jellyfin scans them as soon as setup finishes. Media on two drives works too: type the folder that holds both (like /mnt), then paths like disk1/Movies. If a folder belongs to another user, setup prints the chown command that lets the apps add to it. Afterwards, use Library Import in Sonarr (Series) and Radarr (Movies) so they know what you already have.

- **Always:** Gluetun (VPN), qBittorrent (the only app behind the VPN), Prowlarr, Byparr, Sonarr, Radarr.
- **Optional media apps (on unless you say no):** Jellyfin, SABnzbd, Lidarr, Bazarr, Seerr.
- **Optional helpers for Sonarr and Radarr (on unless you say no):**
  - **Unpackerr:** unzips downloads that come packed in .rar files, so Sonarr, Radarr and Lidarr can import them. BenchBox gives it their keys. It has no page of its own.
  - **Recyclarr** (port 7982): sets Sonarr and Radarr's quality settings from the TRaSH Guides (WEB-1080p for shows, HD Bluray + WEB for movies) and keeps them current every night. Its page signs in with your BenchBox login. Its settings are in `/opt/benchbox/config/recyclarr/recyclarr.yml`, which BenchBox makes once and then leaves to you.
  - **Cleanuparr** (port 11011): clears stuck, slow and fake downloads. Make your account the first time you open it, then add Sonarr (`http://sonarr:8989`), Radarr (`http://radarr:7878`) and qBittorrent (`http://gluetun:8080`). `benchbox keys` shows the keys it asks for.
- **Optional home apps (off unless you say yes):**
  - **Audiobookshelf** (port 13378): audiobooks and podcasts, with its own phone apps. Make your account the first time you open it, then add libraries for `/data/Audiobooks` and `/data/Podcasts`, the Audiobooks and Podcasts folders in your media folder.
  - **Navidrome** (port 4533): plays your music on your phone and in the browser. It signs in with your BenchBox login and plays the Music folder, the same one Lidarr fills. Phone apps made for Subsonic connect with the same address and login. It looks for new music every hour, and right away on drives where it can see changes.
  - **Kavita** (port 5000): reads ebooks, comics and manga in the browser. It signs in with your BenchBox login and comes with two libraries, Books and Comics, in folders of those names inside your media folder. Give each book or series its own folder, like `Books/Dune` or `Comics/Saga`; Kavita skips files sitting loose in Books or Comics. Its view of your media folder is read only.
  - **Nextcloud** (port 8090): your own cloud for files, calendars and contacts. It signs in with your BenchBox login and keeps your files in a Nextcloud folder inside your media folder. The first start takes a few minutes.
  - **Home Assistant** (port 8123): runs your smart home devices from one page. It uses the server's own network so it can find devices. Make your account the first time you open it.
  - **Uptime Kuma** (port 3001): watches your apps and websites and tells you when one goes down. Make your account the first time you open it.
  - **Immich** (port 2283): backs up phone photos and videos, like Google Photos. Make your own account the first time you open it. It needs about 4 GB of memory. It keeps its photos in an Immich folder inside your media folder.
  - **Vaultwarden** (port 8443): a password vault that works with the Bitwarden apps. It runs on https with a certificate BenchBox makes itself, so browsers show a warning the first time; that's expected. The Bitwarden phone apps and browser extensions only connect once the server has a certificate they trust, for example through a reverse proxy with a real domain. The web vault works without one.
  - **Tailscale:** opens your apps away from home. Make a free Tailscale account, put the Tailscale app on your phone, and sign in to the same account. Then open `http://benchbox:8096` for Jellyfin, or `http://benchbox:8888` for the dashboard, from anywhere. Setup asks for an auth key (Tailscale admin page, Settings, Keys), or press Enter and BenchBox prints a sign-in link. `benchbox tailscale` shows the link or the address any time. If Tailscale is already installed on the server, BenchBox uses that and skips its own.
  - **Pi-hole** (admin on port 8053): blocks ads for every device in the house. Set your router's DNS server to the BenchBox server's IP to turn it on. The admin password is your BenchBox password.
  - **Paperless-ngx** (port 8010): files your scanned paperwork and reads every page, so you can search it. It signs in with your BenchBox login. Drop scans and PDFs in the Paperless/Inbox folder in your media folder; it files them in Paperless/Files and empties the Inbox.
  - **Stirling PDF** (port 8070): PDF tools in the browser, like merge, split, sign, shrink and convert. It signs in with your BenchBox login, and nothing you open in it leaves your computer.
  - **RomM** (port 8095): your retro game library, with box art, playable in the browser. It signs in with your BenchBox login. Put games in Games/roms in your media folder, one folder per system, like `Games/roms/snes`, then press Scan in RomM.
  - **Dozzle** (port 9999): every app's log, live in the browser, for when something goes wrong. It signs in with your BenchBox login and can only read, not change anything.
- **Optional mining apps (off unless you say yes):**
  - **MinerSentinel** (port 3080): watches your Bitaxe, NerdQAxe, NMAxe and Avalon miners: hashrate, heat, power, best share, with history. It signs in with your BenchBox login. Setup asks for your miners' addresses and adds them; add more later under Settings, then Devices. If you set up `benchbox notify`, its alerts go to the same phone topic. The dashboard shows how many miners are up and their total hashrate.
  - **Solo pool** (miners connect on port 3333): your own Bitcoin Cash solo pool, ckpool, with its own Bitcoin Cash Node. Point your miners at `stratum+tcp://<server>:3333` with your Bitcoin Cash address as the user (the legacy kind that starts with 1, with `.name` on the end for each miner) and `x` as the password. A block one of them finds pays that address in full, with no pool fee. The node keeps only the newest 10 GB of blocks, so it needs about 30 GB in all, in a BCH-node folder in your media folder. The first time, it reads the whole chain to catch up, which takes a day or more; until then the pool gives miners no work. `benchbox logins` and the dashboard show how far it has got. BenchBox builds ckpool on your computer from a pinned version of its source the first time, which takes a few minutes.
- **Kill switch:** qBittorrent has no network of its own; it uses Gluetun's, and Gluetun's firewall blocks everything outside the VPN. If the VPN drops or Gluetun stops, torrents stop until it's back. SABnzbd isn't behind the VPN, since Usenet uses its own encryption.
- **VPN:** any provider Gluetun supports. Port forwarding into qBittorrent is turned on for PIA and ProtonVPN.
- **Your own VPN:** type `custom` as the provider and give the path to a WireGuard `.conf` or OpenVPN `.ovpn` file. That works for your own server (on a VPS, for example) or any provider that gives you a settings file. BenchBox reads the keys and server address from it. If you opened a port on your server for torrents, enter it and BenchBox lets it through the VPN and sets qBittorrent to use it. The server should be outside your home, or your downloads aren't hidden from your internet provider. An `.ovpn` file needs its certificates inside it.

## Dashboard

Open `http://your-server:8888` for one page with everything on it, refreshed every 10 seconds:

- A status line that says whether anything needs a look.
- Dials for CPU, memory and storage, and a trace of CPU use over the last 6 minutes.
- The VPN: connected or not, the provider, the server it's connected to, the public IP, and the forwarded port with whether it's open (peers can reach qBittorrent), closed or down.
- Download speeds for qBittorrent and SABnzbd.
- A status box for every app, grouped into Watch, Find, Download and Home, that says Healthy or Down, with a few live numbers: shows, movies and artists, what's missing or queued, indexers and any failing, subtitles still needed, pending requests, and ads Pi-hole blocked today. Tap a box to open the app. Gluetun has its own box that says Connected, No VPN (running but not connected) or Down. Apps you didn't install show as Off, with the command that turns them on.
- A yellow banner when updates are ready for any app or for BenchBox itself.
- **Manage BenchBox** buttons: Update apps, Upgrade BenchBox, Back up now, Restore and Status. Each asks for your BenchBox password, then runs the same thing as the command and shows what it prints. The apps restart during an update or a restore, so the page goes quiet for a minute and then catches up. The dashboard has no Docker access itself; the benchbox-updates container runs the job, and only when the dashboard passes it a key from `.env`.
- What's coming up this week from Sonarr, Radarr and Lidarr's calendars, and what Jellyfin added most recently.
- A Built by Kelly's Workbench section at the bottom, with links to kellysworkbench.com and its Donate section.

On Android, open the page in Chrome and choose Add to Home screen for a BenchBox icon. It opens full screen only when the page is reached over https, for example through a reverse proxy; over plain http it opens as a normal Chrome tab.

The containers carry Arcane icon labels, and the dashboard has a health check, so Arcane shows each app's icon and the dashboard as healthy.

## What's wired automatically

- One login (your name and a generated password) on Sonarr, Radarr, Lidarr, Prowlarr, qBittorrent and Jellyfin. `benchbox logins` shows it.
- Media folders Movies, TV and Music, plus downloads, all on one mount so imports are instant.
- qBittorrent and SABnzbd added as download clients, with SABnzbd's folders and categories set.
- Prowlarr synced to Sonarr, Radarr and Lidarr, with Byparr as the Cloudflare solver for indexers tagged `byparr`.
- Jellyfin set up with Movies, Shows and Music libraries.

- Unpackerr given the keys for Sonarr, Radarr and Lidarr, and Recyclarr given the keys for Sonarr and Radarr.
- Nextcloud set up with your login, its own database and your server's address.
- Navidrome and Kavita set up with your login, Navidrome playing your Music folder and Kavita with Books and Comics libraries.
- Paperless-ngx, Stirling PDF, RomM and Dozzle set up with your login.
- MinerSentinel set up with your login and your miners, and the solo pool connected to its node with a password of its own.

Left for you: indexers in Prowlarr, your Usenet server in SABnzbd, and first-time setup in Bazarr, Seerr, Cleanuparr, Audiobookshelf, Home Assistant and Uptime Kuma.

## Watch away from home (Tailscale)

1. Make a free account at tailscale.com (sign in with Google, Microsoft or Apple).
2. On the server, run `benchbox enable tailscale` (or answer y in setup). It prints a sign-in link. An auth key from the Tailscale admin page (Settings, Keys) works instead.
3. Open the link, sign in, and choose Connect. `benchbox tailscale` then says Tailscale is on, and the dashboard's Tailscale box says Connected. In the admin page under Machines, choose Disable key expiry on benchbox so it stays signed in.
4. Install the Tailscale app on your phone and sign in with the same account.
5. Open `http://benchbox:8888` (dashboard) or `http://benchbox:8096` (Jellyfin) from anywhere. If the name doesn't work, use benchbox's 100.x address from the Tailscale app.

## Windows

`BenchBoxSetup.exe` (built from `windows/`) installs BenchBox on Windows 10 2004 or newer, and Windows 11.

- Turns on WSL if needed (one restart; then run setup again and it carries on), then updates it.
- Makes its own Ubuntu 24.04 named `BenchBox` in `C:\BenchBox\Linux`, separate from any other Linux or Docker Desktop.
- Inside it: a user with uid 1000, systemd on, and Windows drives mounted with metadata and owned by uid 1000, so the apps can write to a media folder like `D:\Media`.
- Windows 11: turns on mirrored networking in `%UserProfile%\.wslconfig` (other settings kept) and adds Hyper-V firewall rules for BenchBox's ports only, so phones and TVs reach it at the PC's address. Windows 10 works on the PC itself and through Tailscale.
- Runs the normal `install.sh` in the window, so the questions are the same. The wizard accepts Windows paths like `D:\Media` and defaults to `C:\BenchBox\Media`.
- Adds `BenchBox.exe`, a tray icon that keeps the Linux running while you're signed in, shows status and update count, and opens the dashboard, terminal or updates. Starts at sign-in.
- Desktop and Start menu shortcuts, and an entry in Settings, Apps. Uninstall can save the app settings to `C:\BenchBox` first, removes BenchBox's Linux, shortcuts, firewall rules and the networking change, and leaves media alone.
- Running setup again updates BenchBox and keeps the settings.

Build it with `windows/build.sh` (Go 1.24+, go-winres, Python with Pillow). It isn't code signed, so Windows SmartScreen warns the first time; the guide covers "More info, Run anyway". A code signing certificate removes that.

## Updates and backups

- BenchBox checks for app updates every 6 hours and shows them on the dashboard. `benchbox check` checks right away.
- `benchbox update` (or the dashboard's Update apps button) saves a backup first, then updates the apps. If something breaks, `benchbox restore` puts every app back the way it was.
- Backups are in /opt/benchbox/backups. Each holds your settings and every app's settings (not your media), and the newest 5 are kept. `benchbox backup` makes one any time.
- **Phone alerts:** install the free ntfy app, subscribe to a topic name only you would guess, then run `benchbox notify https://ntfy.sh/your-topic`. You get a test message right away, and one whenever updates are ready. `benchbox notify off` stops them.

## Uninstall

    sudo benchbox uninstall

It asks you to type yes, then removes every BenchBox app and image. It asks whether to keep your settings and backups, so a reinstall picks up where you left off. Your media folder is never touched.

## Commands

    benchbox install | up | update | upgrade | wire | status | logins | keys
    benchbox backup | restore | check | notify <url|off> | tailscale
    benchbox enable <app>     # jellyfin, sabnzbd, lidarr, bazarr, seerr, unpackerr, recyclarr, cleanuparr,
                              # audiobookshelf, navidrome, kavita, immich, vaultwarden, pihole, nextcloud, home-assistant, uptime-kuma,
                              # paperless, stirling-pdf, romm, dozzle, minersentinel, solopool, tailscale
    benchbox disable <app>
    sudo benchbox uninstall

Everything lives in /opt/benchbox. Settings are in `.env`. Your own changes go in `compose.override.yml`, which survives upgrades.

## License

BenchBox is free and open source under the [MIT License](LICENSE). The apps it installs keep their own licenses.

## Releasing a new version

1. Raise the number in `app/VERSION`, so installed copies show that a new BenchBox is out.
2. Build the app files from this folder: `tar -czf benchbox.tar.gz -C app .`
3. Build the Windows setup with `windows/build.sh`.
4. Put `install.sh`, `benchbox.tar.gz`, `windows/BenchBoxSetup.exe`, `app/VERSION` and `app/icon-512.png` (renamed `icon.png`) where they're served at https://kellysworkbench.com/benchbox/. Arcane uses icon.png for the BenchBox container.
5. Make a GitHub release with the same version number and attach `BenchBoxSetup.exe` and `benchbox.tar.gz`.

The guide page shows install.sh inline under "Read the installer". If you change install.sh, paste the new version into that box too.

`benchbox upgrade` re-runs the installer from the site, so publishing a new tarball updates everyone who upgrades. Raise the number in `app/VERSION` with each release, so installed copies show that a new BenchBox is out.
