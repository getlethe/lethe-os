#!/bin/sh
# Build the ISO. Run as root on Debian 13.
#   ARCH=amd64|arm64   target (default amd64)
#   TEST=1             add a root serial console for the automated tests. Never ship it.
set -eu
src="$(cd "$(dirname "$0")" && pwd)"
ARCH="${ARCH:-amd64}"
TEST="${TEST:-0}"
TB_VERSION="${TB_VERSION:-}"
TB_KEY=EF6E286DDA85EA2A4BA7DE684E2C6E8793298290
work="${WORK:-/var/tmp/lethe-$ARCH}"

[ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 1; }
apt-get update -q >/dev/null
apt-get install -y -q live-build gnupg curl ca-certificates xz-utils python3 nftables >/dev/null
# Checked here, natively: inside a cross-built chroot nft cannot run.
sed 's/"debian-tor"/0/' "$src/config/includes.chroot_after_packages/etc/nftables.conf" | nft -c -f -
if [ "$ARCH" != "$(dpkg --print-architecture)" ]; then
	apt-get install -y -q qemu-user-static binfmt-support >/dev/null
fi

# Always take the current Tor Browser; its signature is checked below.
if [ -z "$TB_VERSION" ]; then
	TB_VERSION="$(curl -fsSL https://aus1.torproject.org/torbrowser/update_3/release/download-linux-x86_64.json \
		| python3 -c 'import json,sys; print(json.load(sys.stdin)["version"])')"
fi
case "$TB_VERSION" in
*[!0-9.]*|"") echo "cannot tell the current Tor Browser version" >&2; exit 1 ;;
esac
# The version list is not signed, so an old signed release could be offered. Refuse
# anything older than this; raise it when you build.
TB_MIN=16.0.4
if [ "$(printf '%s\n%s\n' "$TB_MIN" "$TB_VERSION" | sort -V | head -n1)" != "$TB_MIN" ]; then
	echo "Tor Browser $TB_VERSION is older than $TB_MIN, refusing" >&2
	exit 1
fi

mkdir -p "$work/dl"
cd "$work"
# A failed build leaves mounts behind, and they break the next one.
awk -v p="$work/" 'index($2, p) == 1 { print $2 }' /proc/mounts | sort -r | xargs -r umount
lb clean >/dev/null || true
rm -rf chroot binary .build auto config
cp -R "$src/auto" "$src/config" .
chmod +x auto/config config/hooks/normal/*

# Tor Browser: download, then refuse to continue unless the signature checks out.
case "$ARCH" in
amd64) tb_arch=x86_64 ;;
arm64) tb_arch=aarch64 ;;
*) echo "unsupported ARCH $ARCH" >&2; exit 1 ;;
esac
file="tor-browser-linux-$tb_arch-$TB_VERSION.tar.xz"
url="https://dist.torproject.org/torbrowser/$TB_VERSION/$file"
[ -f "dl/$file" ] || { curl -fSL -o "dl/$file.part" "$url" && mv "dl/$file.part" "dl/$file"; }
curl -fsSL -o "dl/$file.asc" "$url.asc"
GNUPGHOME="$(mktemp -d)"
export GNUPGHOME
curl -fsSL "https://keys.openpgp.org/vks/v1/by-fingerprint/$TB_KEY" | gpg --quiet --import
gpg --status-fd 1 --verify "dl/$file.asc" "dl/$file" | grep -q "^\[GNUPG:\] VALIDSIG .*$TB_KEY\$" \
	|| { echo "Tor Browser signature check FAILED" >&2; exit 1; }
rm -rf "$GNUPGHOME"
opt=config/includes.chroot_after_packages/opt
mkdir -p "$opt"
tar -xJf "dl/$file" -C "$opt"
chmod -R a+rX "$opt/tor-browser"
# The signature covers the files, not the name: check the version inside.
python3 -I -c 'import json,sys; v=json.load(open(sys.argv[1]))["version"]; sys.exit(0 if v==sys.argv[2] else f"the download is version {v}, not {sys.argv[2]}")' \
	"$opt/tor-browser/Browser/tbb_version.json" "$TB_VERSION"
# Tor Browser's own bridge list, for lethe-bridges --builtin.
mkdir -p config/includes.chroot_after_packages/usr/share/lethe
python3 - "$opt/tor-browser/Browser/omni.ja" config/includes.chroot_after_packages/usr/share/lethe/pt_config.json <<'PY'
import json, sys, zipfile
data = zipfile.ZipFile(sys.argv[1]).read("chrome/toolkit/content/global/pt_config.json")
assert json.loads(data)["bridges"]["obfs4"], "no built-in obfs4 bridges"
open(sys.argv[2], "wb").write(data)
PY

mkdir -p config/includes.chroot_after_packages/etc
date -u +%s > config/includes.chroot_after_packages/etc/lethe-build

extra=""
if [ "$TEST" = 1 ]; then
	cp -R "$src/test/includes/." config/includes.chroot_after_packages/
	echo x11-utils > config/package-lists/test.list.chroot # the tests read window titles
	case "$ARCH" in
	amd64) extra="console=tty0 console=ttyS0,115200 plymouth.ignore-serial-consoles" ;;
	arm64) extra="console=tty0 console=ttyAMA0,115200 plymouth.ignore-serial-consoles" ;;
	esac
fi

ARCH="$ARCH" EXTRA_PARAMS="$extra" lb config
lb build
ls -l "$work"/*.iso
