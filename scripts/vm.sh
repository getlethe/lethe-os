#!/bin/sh
# Debian 13 build VM for Apple Silicon Macs.
#   scripts/vm.sh start | ssh [CMD] | build [env...] | stop
set -eu
root="$(cd "$(dirname "$0")/.." && pwd)"
vm="$root/build-vm"
port=2222
ssh_opts="-i $vm/key -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile=$vm/known_hosts -o LogLevel=ERROR"
img=debian-13-generic-arm64.qcow2
base=https://cloud.debian.org/images/cloud/trixie/latest

vssh() { ssh $ssh_opts -p $port root@127.0.0.1 "$@"; }

start() {
	mkdir -p "$vm/seed"
	cd "$vm"
	if [ ! -f "$img" ]; then
		curl -fSL -o "$img.part" "$base/$img"
		want=$(curl -fsSL "$base/SHA512SUMS" | awk -v f="$img" '$2==f{print $1}')
		got=$(shasum -a 512 "$img.part" | awk '{print $1}')
		[ -n "$want" ] && [ "$want" = "$got" ] || { echo "checksum mismatch" >&2; exit 1; }
		mv "$img.part" "$img"
	fi
	[ -f key ] || ssh-keygen -q -t ed25519 -N '' -f key
	[ -f disk.qcow2 ] || rm -f known_hosts # a new disk makes a new host key
	[ -f disk.qcow2 ] || qemu-img create -q -f qcow2 -b "$img" -F qcow2 disk.qcow2 80G
	cat > seed/user-data <<CLOUD
#cloud-config
disable_root: false
users:
  - name: root
    ssh_authorized_keys: ["$(cat key.pub)"]
CLOUD
	printf 'instance-id: lethe-builder\nlocal-hostname: builder\n' > seed/meta-data
	rm -f seed.iso
	hdiutil makehybrid -quiet -iso -joliet -default-volume-name cidata -o seed.iso seed
	qemu-system-aarch64 -machine virt -accel hvf -cpu host -smp 10 -m 8G \
		-bios /opt/homebrew/share/qemu/edk2-aarch64-code.fd \
		-drive if=virtio,file=disk.qcow2 \
		-drive if=virtio,format=raw,readonly=on,file=seed.iso \
		-netdev user,id=n,hostfwd=tcp:127.0.0.1:$port-:22 -device virtio-net-pci,netdev=n \
		-display none -serial file:serial.log -daemonize -pidfile qemu.pid
	for _ in $(seq 60); do vssh true 2>/dev/null && return 0; sleep 3; done
	echo "VM did not come up, see $vm/serial.log" >&2
	exit 1
}

case "${1-}" in
start) start ;;
ssh) shift; vssh "$@" ;;
build)
	shift
	COPYFILE_DISABLE=1 tar -C "$root" -cf - auto config test build.sh | vssh 'rm -rf /root/src && mkdir /root/src && tar -xf - -C /root/src'
	vssh "cd /root/src && env $* ./build.sh"
	;;
iso)
	# One step to get a fresh release image with current security fixes.
	vm_build() { COPYFILE_DISABLE=1 tar -C "$root" -cf - auto config test build.sh | vssh 'rm -rf /root/src && mkdir /root/src && tar -xf - -C /root/src && cd /root/src && ARCH=amd64 DEBIAN_FRONTEND=noninteractive ./build.sh'; }
	vm_build
	vssh 'cat /var/tmp/lethe-amd64/*.iso' > "$root/lethe-amd64.iso.part"
	want=$(vssh 'cat /var/tmp/lethe-amd64/*.iso | sha256sum' | cut -d' ' -f1)
	got=$(shasum -a 256 "$root/lethe-amd64.iso.part" | cut -d' ' -f1)
	[ "$want" = "$got" ] || { echo "checksum mismatch" >&2; exit 1; }
	mv "$root/lethe-amd64.iso.part" "$root/lethe-amd64.iso"
	printf '%s  lethe-amd64.iso\n' "$want" > "$root/lethe-amd64.iso.sha256"
	rm -f "$root/lethe-amd64.iso.sig"
	ls -lh "$root/lethe-amd64.iso"
	;;
stop) vssh poweroff || kill "$(cat "$vm/qemu.pid")" ;;
*) echo "usage: $0 start | ssh [CMD] | build [VAR=value...] | iso | stop" >&2; exit 1 ;;
esac
