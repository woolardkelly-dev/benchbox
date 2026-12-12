#!/bin/sh
# BenchBox installer. Usage: curl -fsSL https://kellysworkbench.com/benchbox/install.sh | sudo sh
# Re-running it (or "benchbox upgrade") updates benchbox and keeps your settings.
set -eu
URL=${BENCHBOX_URL:-https://kellysworkbench.com/benchbox}

main() {
  [ "$(id -u)" = 0 ] || { echo "Please run with sudo."; exit 1; }
  command -v docker >/dev/null || curl -fsSL https://get.docker.com | sh
  [ -n "${SUDO_USER:-}" ] && usermod -aG docker "$SUDO_USER"

  mkdir -p /opt/benchbox/app
  curl -fsSL "$URL/benchbox.tar.gz" | tar -xz -C /opt/benchbox/app
  docker build -q -t benchbox /opt/benchbox/app >/dev/null

  cat > /usr/local/bin/benchbox <<WRAP
#!/bin/sh
[ "\${1:-}" = upgrade ] && exec sh -c 'curl -fsSL $URL/install.sh | sudo sh'
if [ "\${1:-}" = uninstall ]; then
  [ "\$(id -u)" = 0 ] || { echo "Please run: sudo benchbox uninstall"; exit 1; }
  docker run --rm -it --network host -v /var/run/docker.sock:/var/run/docker.sock -v /opt/benchbox:/opt/benchbox benchbox uninstall || exit 1
  docker rmi -f benchbox >/dev/null 2>&1; rm -f /usr/local/bin/benchbox; rmdir /opt/benchbox 2>/dev/null
  echo "BenchBox is gone. To install it again: curl -fsSL $URL/install.sh | sudo bash"; exit 0
fi
t=; [ -t 0 ] && t=-t
tz=\$(cat /etc/timezone 2>/dev/null || timedatectl show -p Timezone --value 2>/dev/null || echo UTC)
exec docker run --rm -i \$t --network host \\
  -v /var/run/docker.sock:/var/run/docker.sock -v /opt/benchbox:/opt/benchbox -v /:/host:ro \\
  -e BENCHBOX_URL=$URL -e HOST_PWD="\$PWD" -e HOST_HOME="\${SUDO_USER:+\$(getent passwd \$SUDO_USER | cut -d: -f6)}" \\
  -e WSL=\$(grep -qi microsoft /proc/version && echo 1) -e HOST_UID=\${SUDO_UID:-\$(id -u)} -e HOST_GID=\${SUDO_GID:-\$(id -g)} -e TZ=\$tz \\
  benchbox "\$@"
WRAP
  chmod +x /usr/local/bin/benchbox

  tty=/dev/tty; (: <"$tty") 2>/dev/null || tty=/dev/stdin
  if [ -f /opt/benchbox/.env ]; then benchbox up; else benchbox install <"$tty"; fi
}
main "$@"
