#!/bin/sh
# Sign the image with your own release key (made on first use; give it a passphrase).
set -eu
root="$(cd "$(dirname "$0")/.." && pwd)"
iso="${1:-$root/lethe-amd64.iso}"
if [ ! -f "$root/release-key" ]; then
	ssh-keygen -t ed25519 -C lethe-release -f "$root/release-key"
	cp "$root/release-key.pub" "$root/release.pub"
fi
rm -f "$iso.sig"
ssh-keygen -Y sign -f "$root/release-key" -n lethe-iso "$iso"
