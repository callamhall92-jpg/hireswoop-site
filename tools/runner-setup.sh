#!/usr/bin/env bash
# Sets up a fresh Ubuntu 24.04 server as self-hosted GitHub Actions runners for private repositories.
# Run once as root:  sudo bash runner-setup.sh
# It asks for each repository (owner/name), the one-hour token from that repository's
# Settings > Actions > Runners > New self-hosted runner page, and how many runners to start.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo."; exit 1; }
export DEBIAN_FRONTEND=noninteractive

echo "== System updates, security patches and basic tools"
timedatectl set-timezone Europe/London || true
apt-get update -q
apt-get -y -q upgrade
apt-get -y -q install git curl jq unzip python3 python3-venv python3-pip unattended-upgrades ufw build-essential
dpkg-reconfigure -f noninteractive unattended-upgrades
cat > /etc/apt/apt.conf.d/52automatic-reboot <<'C'
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-Time "04:00";
C

echo "== Swap file (helps when a browser job runs)"
if ! swapon --show | grep -q /swapfile; then
  fallocate -l 4G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "== Firewall: nothing comes in except SSH; the runners only connect out"
ufw default deny incoming
ufw default allow outgoing
ufw allow OpenSSH
ufw --force enable

echo "== Browser libraries for page copies that need a real browser"
python3 -m venv /opt/playwright
/opt/playwright/bin/pip install -q playwright==1.49.1
/opt/playwright/bin/playwright install-deps chromium

VERSION=$(curl -fsSL https://api.github.com/repos/actions/runner/releases/latest | jq -r .tag_name | sed 's/^v//')
echo "== GitHub runner version $VERSION"
curl -fsSL -o /opt/actions-runner.tar.gz "https://github.com/actions/runner/releases/download/v${VERSION}/actions-runner-linux-x64-${VERSION}.tar.gz"
/bin/bash -c "mkdir -p /tmp/rdeps && tar xzf /opt/actions-runner.tar.gz -C /tmp/rdeps && /tmp/rdeps/bin/installdependencies.sh" >/dev/null

while true; do
  echo
  read -rp "GitHub repository as owner/name (leave blank to finish): " REPO
  [ -z "$REPO" ] && break
  TOKEN=""
  if [[ "$REPO" == *"--token"* ]]; then                 # the whole ./config.sh line was pasted: take both parts from it
    TOKEN=$(sed -E 's/.*--token[ ]+([A-Za-z0-9]+).*/\1/' <<<"$REPO")
  fi
  REPO=$(sed -E 's#.*github\.com/##; s#[ ].*##; s#/$##' <<<"$REPO")
  [[ "$REPO" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]] || { echo "That doesn't look like owner/name. Try again."; continue; }
  [ -z "$TOKEN" ] && { read -rsp "Runner token for $REPO (hidden as you type): " TOKEN; echo; }
  read -rp "How many runners for $REPO? " COUNT
  NAME=$(basename "$REPO")
  USERNAME="gh-$NAME"
  id "$USERNAME" >/dev/null 2>&1 || useradd -m -s /bin/bash "$USERNAME"
  for i in $(seq 1 "$COUNT"); do
    DIR="/home/$USERNAME/runner-$i"
    mkdir -p "$DIR" && tar xzf /opt/actions-runner.tar.gz -C "$DIR" && chown -R "$USERNAME:$USERNAME" "$DIR"
    sudo -u "$USERNAME" bash -c "cd '$DIR' && ./config.sh --unattended --replace --url 'https://github.com/$REPO' --token '$TOKEN' --name '$(hostname)-$NAME-$i' --labels vps --work _work"
    (cd "$DIR" && ./svc.sh install "$USERNAME" >/dev/null && ./svc.sh start >/dev/null)
    echo "   runner $i for $REPO is running"
  done
done

echo
echo "Done. Each repository's Settings > Actions > Runners page should now show its runners as Idle."
