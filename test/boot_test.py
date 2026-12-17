#!/usr/bin/env python3
"""Boot a TEST=1 ISO in QEMU and check the promises it makes. Apple Silicon, arm64 ISO.

usage: test/boot_test.py build-vm/test-arm64.iso
Needs the build VM running (it makes the fake host disk).
"""
import hashlib, os, re, secrets, shutil, socket, struct, subprocess, sys, tempfile, threading, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ISO = os.path.abspath(sys.argv[1])
MODE = os.environ.get("MODE", "normal")    # or "restricted": the second boot entry, with a wrong clock
END = os.environ.get("END", "shutdown")    # or "restart", or "pull" (yank the USB stick)
OUT = os.path.join(ROOT, "build-vm", "test-run")
REAL_MAC = "52:54:00:12:34:56"
RAM_BASE, RAM_SIZE = 0x40000000, 4 << 30
results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"\n     {detail[-800:]}"), flush=True)


def connect(path):
    for _ in range(100):
        try:
            s = socket.socket(socket.AF_UNIX)
            s.connect(path)
            return s
        except OSError:
            time.sleep(0.2)
    raise SystemExit(f"cannot connect to {path}")


class Console:
    def __init__(self, sock, log):
        self.s, self.log, self.buf, self.n = sock, open(log, "wb"), "", 0

    def expect(self, pattern, timeout):
        end = time.time() + timeout
        while time.time() < end:
            m = re.search(pattern, self.buf)
            if m:
                before, self.buf = self.buf[: m.start()], self.buf[m.end():]
                return before, m
            self.s.settimeout(1)
            try:
                data = self.s.recv(65536)
            except socket.timeout:
                continue
            if not data:
                break
            self.log.write(data)
            self.log.flush()
            self.buf += re.sub(r"\x1b\[[0-9;?]*[a-zA-Z]|\x1b\][^\x07]*\x07|\r", "", data.decode("utf-8", "replace"))
        raise TimeoutError(f"no match for {pattern!r}: {self.buf[-500:]}")

    def send(self, text):
        self.s.sendall(text.encode() + b"\n")

    def run(self, cmd, timeout=90):
        self.n += 1
        tag = f"@{self.n}@"
        self.buf = ""
        # The quotes keep the echoed command line from matching the end marker.
        self.send(f"{cmd}; echo \"@\"{self.n}@ $?")
        out, m = self.expect(tag + r" (\d+)\n", timeout)
        return int(m.group(1)), out.split("\n", 1)[-1].strip()


class Monitor:
    def __init__(self, sock):
        self.s = sock
        self._read()

    def _read(self):
        data = b""
        self.s.settimeout(120)
        while not data.endswith(b"(qemu) "):
            data += self.s.recv(65536)
        return data.decode("utf-8", "replace")

    def cmd(self, text):
        self.s.sendall(text.encode() + b"\n")
        return self._read()


def dump_contains(mon, marker, path):
    mon.cmd("stop")
    found, tail, step = 0, b"", 1 << 30  # HMP pmemsave takes a 32-bit size
    for base in range(RAM_BASE, RAM_BASE + RAM_SIZE, step):
        reply = mon.cmd(f'pmemsave {base:#x} {step:#x} "{path}"')
        if not os.path.exists(path) or os.path.getsize(path) != step:
            raise RuntimeError(f"memory dump failed: {reply[-300:]}")
        with open(path, "rb") as f:
            while chunk := f.read(8 << 20):
                found += (tail + chunk).count(marker)
                tail = chunk[-(len(marker) - 1):]
        os.unlink(path)
    mon.cmd("cont")
    return found


def by_hand(con, mon, command):
    """Run something that waits for a gesture, make it, return (exit status, output)."""
    con.run(f"rm -f /tmp/hand.rc; ({command} >/tmp/hand.log 2>&1; echo $? >/tmp/hand.rc) >/dev/null 2>&1 & true")
    con.run("for i in $(seq 40); do pgrep -f 'sbin/lethe-hands' >/dev/null && break; sleep 0.5; done; sleep 2", 60)
    mon.cmd("sendkey shift-shift_r 3000")
    time.sleep(5)
    _, out = con.run("for i in $(seq 60); do [ -s /tmp/hand.rc ] && break; sleep 0.5; done; cat /tmp/hand.log; echo RC=$(cat /tmp/hand.rc)", 60)
    status = re.search(r"RC=(\d*)", out)
    return (int(status[1]) if status and status[1] else -1), out


def restricted(con, mon):
    """The second boot entry: wrong clock, bridges, sign-in page."""
    _, out = con.run("date -u +%s")
    drift = abs(int(out.split()[-1]) - time.time())
    _, log = con.run("journalctl -u lethe-clock -o cat | tail -5")
    check("wrong clock (+6 months) corrected from Tor data", drift < 3 * 3600, f"off by {drift:.0f}s; {log}")
    con.run("export U='runuser -u user -- env DISPLAY=:0 XAUTHORITY=/home/user/.Xauthority HOME=/home/user XDG_RUNTIME_DIR=/run/user/1000'")

    rc, out = con.run("runuser -u user -- sudo -n /usr/local/sbin/lethe-bridges --builtin", 60)
    check("a program alone cannot set bridges", rc != 0 and "not confirmed" in out.lower(), out)
    rc, out = by_hand(con, mon, "runuser -u user -- sudo -n /usr/local/sbin/lethe-bridges --builtin")
    check("built-in bridges accepted", rc == 0, out)
    # Only the restarted daemon's own log: older lines, and the clock jump, would mislead.
    mine = "journalctl -o cat _PID=$(systemctl show -p MainPID --value tor@default)"
    rc, out = con.run(f"for i in $(seq 120); do {mine} | grep -q 'Bootstrapped 100%' && break; sleep 2; done;"
                      f" {mine} | grep -q 'Bootstrapped 100%' && pgrep -u debian-tor obfs4proxy", 280)
    if rc:
        _, out = con.run(f"{mine} | grep -iE 'bridge|obfs|plug|warn|managed|Bootstrapped' | cut -c1-170 | tail -15; pgrep -af obfs4proxy")
    check("Tor connects through obfs4 bridges", rc == 0, out)
    rc, out = by_hand(con, mon, "echo 'obfs4 1.2.3.4:80 $(reboot)' | runuser -u user -- sudo -n /usr/local/sbin/lethe-bridges")
    check("malformed bridge lines rejected", rc != 0 and "Not a usable" in out, out)

    by_hand_started = "$U lethe-box portal >/tmp/portal.log 2>&1 & true"
    con.run(by_hand_started)
    con.run("for i in $(seq 40); do pgrep -f 'sbin/lethe-hands' >/dev/null && break; sleep 0.5; done; sleep 2", 60)
    mon.cmd("sendkey shift-shift_r 3000")
    rc, out = con.run("sleep 45; pgrep -u clearnet -x firefox-esr >/dev/null || { cat /tmp/portal.log; journalctl -u lethe-portal | tail; false; }", 90)
    check("sign-in browser runs as its own user", rc == 0, out)
    mon.cmd(f'screendump "{OUT}/portal.ppm"')
    fetch = "python3 -c \"import urllib.request as u;print(u.urlopen('http://detectportal.firefox.com/success.txt',timeout=30).read())\""
    _, out = con.run(f"runuser -u clearnet -- {fetch}")
    check("sign-in user reaches the network directly", "success" in out, out)
    probe = "python3 -c \"import urllib.request as u;print(u.urlopen('https://check.torproject.org/api/ip',timeout=60).read())\""
    _, out = con.run(f"runuser -u user -- {probe}", 90)
    check("everyone else still goes through Tor meanwhile", '"IsTor":true' in out, out)
    con.run("pkill -u user -x Xephyr; sleep 8")
    _, out = con.run("nft list set inet lethe clearnet_uids")
    check("direct access removed when the browser closes", "elements" not in out, out)


def features(con, mon):
    """Privacy switches and the bundled programs."""
    user = ("runuser -u user -- env XDG_RUNTIME_DIR=/run/user/1000 HOME=/home/user"
            " DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus")
    switch = "runuser -u user -- sudo -n /usr/local/sbin/lethe-switch"

    rc, out = con.run("for p in libreoffice thunderbird onboard atril mpv onionshare lethe-box lethe-files lethe-archive lethe-sound lethe-wifi"
                      " lethe-edit lethe-view lethe-shot lethe-clean lethe-settings lethe-mnemosyne-gui; do command -v $p >/dev/null || echo missing $p; done")
    check("viewers, office, mail and sharing programs installed", "missing" not in out, out)
    _, out = con.run("pgrep -u user -af 'libxkb|libpulseaudio' | grep -c wrapper")
    check("keyboard layout and volume in the panel", "2" in out.splitlines(), out)
    _, out = con.run("sysctl -n kernel.unprivileged_bpf_disabled kernel.io_uring_disabled kernel.sysrq | tr '\\n' ' '")
    check("extra kernel hardening applied", out.split() == ["1", "2", "0"], out)

    # USB: a keyboard plugged in later is refused, a drive is not.
    blocked = "sleep 6; grep -l '^0' /sys/bus/usb/devices/*/authorized | wc -l"
    mon.cmd("device_add usb-kbd,id=extra")
    _, out = con.run(blocked)
    check("USB keyboard plugged in after boot is refused", out.split()[-1:] == ["1"], out)
    mon.cmd("device_del extra")
    mon.cmd("device_add usb-storage,id=drive,drive=spare,removable=on")
    _, out = con.run(blocked + "; lsblk -dnro TRAN,SIZE | grep -c '^usb 32M'; " + user + " gio mount -li | grep -ci drive")
    lines = out.split()[-3:]
    check("USB drive plugged in after boot works",
          lines[:2] == ["0", "1"] and lines[-1].isdigit() and int(lines[-1]) > 0, out)
    mon.cmd("device_del drive")
    def confirmed(what, feed=""):
        """Ask for a switch, then make the gesture on the (virtual) hardware keyboard."""
        con.run(f"rm -f /tmp/sw.rc; ({feed}{switch} {what} >/tmp/sw.log 2>&1; echo $? >/tmp/sw.rc) >/dev/null 2>&1 & true")
        # Press only once it is listening: keys already held when it starts do not count.
        con.run("for i in $(seq 40); do pgrep -f 'sbin/lethe-hands' >/dev/null && break; sleep 0.5; done; sleep 2", 60)
        mon.cmd("sendkey shift-shift_r 3000")
        out = con.run("for i in $(seq 60); do [ -s /tmp/sw.rc ] && break; sleep 0.5; done; echo RC=$(cat /tmp/sw.rc)", 60)[1]
        # The keys are still down when it accepts. Plugging in a keyboard now would take
        # the release with it and leave Shift stuck on the first one.
        time.sleep(3)
        return "RC=0" in out

    rc, out = con.run(f"{switch} camera on", 60)
    check("a program alone cannot switch the camera on", rc != 0 and "not confirmed" in out, out)
    rc, out = con.run("runuser -u user -- usbguard set-parameter ImplicitPolicyTarget allow")
    check("user cannot talk to the USB blocker directly", rc != 0, out)
    check("USB switch works once confirmed by hand", confirmed("usb on"), con.run("cat /tmp/sw.log")[1])
    mon.cmd("device_add usb-kbd,id=extra2")
    _, out = con.run(blocked)
    check("USB devices allowed once switched on", out == "0", out)
    mon.cmd("device_del extra2")
    con.run(f"{switch} usb off")

    off = con.run("test ! -e /sys/module/uvcvideo")[0] == 0
    on = confirmed("camera on") and con.run("test -e /sys/module/uvcvideo")[0] == 0
    con.run(f"{switch} camera off")
    after = con.run("test ! -e /sys/module/uvcvideo")[0] == 0
    check("camera off until switched on by hand", off and on and after,
          f"off at start {off}, on after gesture {on}, off again {after}; " + con.run("cat /tmp/sw.log")[1])

    con.run(f"({switch} camera on >/tmp/sw.log 2>&1; echo $? >/tmp/sw.rc) & true")
    time.sleep(4)
    mon.cmd("mouse_button 2")  # QEMU: 2 is the right button
    time.sleep(7)
    mon.cmd("mouse_button 0")
    time.sleep(3)
    check("holding the right mouse button also confirms", "RC=0" in con.run("echo RC=$(cat /tmp/sw.rc)")[1],
          con.run("cat /tmp/sw.log")[1])
    con.run(f"{switch} camera off")

    mics = f"sleep 6; {user} pactl list short sources | grep -c alsa_input; {user} pactl list short sinks | grep -c alsa_output"
    _, out = con.run(mics)
    check("microphone off, speakers on", out.split()[-2:] == ["0", "1"], out)
    rc, out = con.run("! ls /dev/snd/pcmC*D*c")
    check("no microphone device exists while off", rc == 0, out)
    confirmed("mic on")
    restart = f"{user} systemctl --user restart wireplumber pipewire pipewire-pulse"
    con.run(restart)
    _, out = con.run(mics)
    check("microphone on once confirmed", out.split()[-2:] == ["1", "1"], out)
    con.run(f"{switch} mic off; {restart}")
    _, out = con.run(mics)
    check("microphone off again", out.split()[-2:] == ["0", "1"], out)
    rc, out = con.run(f"{user} pactl load-module module-null-sink")
    check("sound server refuses to load modules", rc != 0, out)

    # Screen lock, typed through the rhythm scrambler.
    rc, out = con.run("$U lethe-lock --quiet && ! pgrep -u user xsecurelock")
    check("no lock until a password is chosen", rc == 0, out)
    rc, out = con.run(f"echo evil0000 | {switch} lockpass", 60)
    check("a program alone cannot set the lock password", rc != 0 and "not confirmed" in out, out)
    once = confirmed("lockpass", "echo pass1234 | ")
    rc, out = con.run(f"! echo other | {switch} lockpass")
    check("lock password is set once per session", once and rc == 0, out)
    rc, out = con.run(f"{switch} typing on && sleep 5 && systemctl is-active lethe-jitter && grep -q lethe-jitter /proc/bus/input/devices")
    check("typing scrambler running", rc == 0, out or con.run("journalctl -u lethe-jitter | tail -8")[1])
    con.run("$U lethe-lock >/tmp/lock.log 2>&1 & true")

    def attempt(password):
        time.sleep(3)
        mon.cmd("sendkey shift")
        time.sleep(2)
        for key in password:
            mon.cmd(f"sendkey {key}")
            time.sleep(0.2)
        mon.cmd("sendkey ret")
        time.sleep(8)
        return con.run("pgrep -u user -x xsecurelock")[0] == 0

    check("screen stays locked on a wrong password", attempt("wrong999"), con.run("cat /tmp/lock.log")[1])
    mon.cmd(f'screendump "{OUT}/lock.ppm"')
    check("right password unlocks, typed through the scrambler", not attempt("pass1234"), con.run("cat /tmp/lock.log")[1])
    con.run("pkill -9 xsecurelock")
    check("typing scrambler switches off once confirmed, while it holds the keyboard",
          confirmed("typing off") and con.run("systemctl is-active lethe-jitter")[0] != 0, con.run("cat /tmp/sw.log")[1])

    con.run("$U lethe-settings privacy >/tmp/privacy.log 2>&1 & true")
    time.sleep(10)
    mon.cmd(f'screendump "{OUT}/privacy.ppm"')
    rc, out = con.run("pgrep -u user -f 'lethe-settings privacy' >/dev/null || { cat /tmp/privacy.log; false; }")
    check("privacy window opens", rc == 0, out)
    con.run("pkill -u user -f 'lethe-settings privacy'")

    # Sandboxes and our own programs, on the real desktop.
    con.run("install -d -o user -g user /home/user/Documents /home/user/Pictures;"
            " echo text > /home/user/Documents/n.txt; echo secret > /home/user/secret-key;"
            " cp /usr/share/icons/hicolor/scalable/apps/lethe.svg /home/user/Pictures/pic.svg; chown -R user: /home/user/Documents /home/user/Pictures /home/user/secret-key")
    for kind, arg, proc in (("image", "/home/user/Pictures/pic.svg", "lethe-view"), ("office", "/home/user/Documents/n.txt", "soffice.bin"),
                            ("pdf", "", "atril"), ("archive", "", "lethe-archive")):
        con.run(f"$U lethe-box {kind} {arg} >/tmp/box.log 2>&1 & true")
        time.sleep(20)
        mon.cmd(f'screendump "{OUT}/box-{kind}.ppm"')
        rc, out = con.run(f"for p in $(pgrep -u user -f {proc}); do r=/proc/$p/root/home/user; [ -d $r ] && [ ! -e $r/secret-key ]"
                          " && [ $(readlink /proc/$p/ns/net) != $(readlink /proc/1/ns/net) ] && echo boxed; done")
        check(f"{kind} opens in a sandbox without network or private files", "boxed" in out, con.run("tail -8 /tmp/box.log")[1])
        con.run("pkill -u user -x Xephyr; true")
        time.sleep(3)
    rc, out = con.run("grep -h '^Exec=' /usr/local/share/applications/*.desktop")
    check("menu entries of risky programs go through the sandbox", rc == 0 and out.count("lethe-box") >= 6, out)
    for app in ("lethe-files", "lethe-sound", "lethe-wifi", "lethe-shot", "lethe-clean"):
        con.run(f"$U {app} >/tmp/app.log 2>&1 & true")
        time.sleep(7)
        mon.cmd(f'screendump "{OUT}/{app}.ppm"')
        rc, out = con.run(f"pgrep -u user -f 'bin/{app}' >/dev/null && ! grep -q Traceback /tmp/app.log")
        check(f"{app} opens", rc == 0, con.run("tail -8 /tmp/app.log")[1])
        con.run(f"pkill -u user -f 'bin/{app}'; true")

    # The filtered control port, and a real onion share through it.
    probe = ("import socket\n"
             "s=socket.create_connection(('127.0.0.1',9051)); f=s.makefile('rwb')\n"
             "for c in ['AUTHENTICATE','GETINFO address','ADD_ONION NEW:BEST Port=80,10.0.2.2:80','ADD_ONION NEW:BEST Port=80,9040','GETINFO circuit-status']:\n"
             "    f.write((c+'\\r\\n').encode()); f.flush(); print(f.readline()[:3].decode())\n")
    con.run(f"echo {probe.encode().hex()} | python3 -c 'import sys;sys.stdout.buffer.write(bytes.fromhex(sys.stdin.read()))' > /tmp/c.py")
    _, out = con.run("runuser -u user -- python3 /tmp/c.py")
    check("control filter hides the real address and blocks other targets", out.split() == ["250", "510", "510", "510", "510"], out)
    web = ("import socket\n"
           "s=socket.create_connection(('127.0.0.1',9051)); s.settimeout(5)\n"
           "s.sendall(b'POST / HTTP/1.1\\r\\n\\r\\nGETINFO version\\r\\n'); print('got', len(s.recv(100)))\n")
    con.run(f"echo {web.encode().hex()} | python3 -c 'import sys;sys.stdout.buffer.write(bytes.fromhex(sys.stdin.read()))' > /tmp/w.py")
    _, out = con.run("runuser -u user -- python3 /tmp/w.py")
    check("control filter hangs up on web requests", out.split()[-2:] == ["got", "0"], out)
    con.run("echo hello > /home/user/shared-note.txt; chown user: /home/user/shared-note.txt")
    con.run(f"{user} onionshare-cli --config /home/user/.config/onionshare/onionshare.json --public /home/user/shared-note.txt >/tmp/os.log 2>&1 & true")
    _, url = con.run("for i in $(seq 120); do grep -m1 -oE 'http://[a-z2-7]{56}\\.onion' /tmp/os.log && break; sleep 3; done", 420)
    fetch = ("for i in $(seq 8); do python3 -c \"import requests;p={'http':'socks5h://127.0.0.1:9050'};"
             "print(requests.get('" + url + "',proxies=p,timeout=60).text)\" | grep -q shared-note && break; sleep 10; done")
    rc, out = con.run(fetch, 700)
    check("OnionShare serves a file over an onion address", url.startswith("http://") and rc == 0, con.run("tail -15 /tmp/os.log")[1])
    con.run("pkill -u user -f onionshare")


def read_pcap(path):
    data = open(path, "rb").read()
    endian = "<" if data[:4] == b"\xd4\xc3\xb2\xa1" else ">"
    pos = 24
    while pos + 16 <= len(data):
        _, _, size, _ = struct.unpack(endian + "IIII", data[pos:pos + 16])
        yield data[pos + 16:pos + 16 + size]
        pos += 16 + size


def vm(*cmd):
    return subprocess.run([os.path.join(ROOT, "scripts/vm.sh"), "ssh", *cmd], check=True, capture_output=True).stdout


shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)
disk, pcap = f"{OUT}/host-disk.img", f"{OUT}/net.pcap"
# A "host disk" with a swap partition, which the live system must not touch.
with open(disk, "wb") as f:
    # No loop devices: they race with image builds running in the same VM.
    f.write(vm("set -e; cd /tmp; rm -f d s; truncate -s 64M d; echo 'label: gpt\n,,S' | sfdisk -q d;"
               " truncate -s 60M s; mkswap -q s; dd if=s of=d bs=1M seek=1 conv=notrunc status=none; cat d"))
disk_hash = hashlib.sha256(open(disk, "rb").read()).hexdigest()
vault = f"{OUT}/vault.img"
open(vault, "wb").truncate(128 << 20)
spare = f"{OUT}/spare.img"
open(spare, "wb").truncate(32 << 20)

socks = tempfile.mkdtemp(dir="/tmp", prefix="sh-")  # unix socket paths must be short
rtc = ["-rtc", "base=2027-06-01T12:00:00"] if MODE == "restricted" else []
qemu = subprocess.Popen([
    "qemu-system-aarch64", "-machine", "virt", "-accel", "hvf", "-cpu", "host", "-smp", "4", "-m", "4G",
    "-bios", "/opt/homebrew/share/qemu/edk2-aarch64-code.fd",
    "-device", "qemu-xhci", "-device", "usb-storage,drive=cd,id=stick,removable=on,bootindex=0",
    "-drive", f"if=none,id=cd,format=raw,readonly=on,file={ISO}",
    "-drive", f"if=virtio,format=raw,file={disk}",
    "-drive", f"if=virtio,format=raw,file={vault}",
    "-netdev", "user,id=n", "-device", f"virtio-net-pci,netdev=n,mac={REAL_MAC},romfile=",
    "-object", f"filter-dump,id=d,netdev=n,file={pcap}",
    "-audiodev", "none,id=a", "-device", "intel-hda", "-device", "hda-duplex,audiodev=a",
    "-drive", f"if=none,id=spare,format=raw,file={spare}",
    "-device", "virtio-gpu-pci", "-device", "usb-kbd", "-device", "usb-tablet",
    *rtc, "-display", "none", "-action", "reboot=shutdown,shutdown=pause",  # keep RAM after either
    "-serial", f"unix:{socks}/serial,server=on,wait=off",
    "-monitor", f"unix:{socks}/monitor,server=on,wait=off",
])
try:
    con = Console(connect(f"{socks}/serial"), f"{OUT}/serial.log")
    mon = Monitor(connect(f"{socks}/monitor"))
    time.sleep(15)
    mon.cmd(f'screendump "{OUT}/bootmenu.ppm"')
    if MODE == "restricted":
        pass
    # Lethe, safe graphics, keyboard fix, load into RAM, restricted.
    for _ in range({"restricted": 4, "toram": 3, "keyboard": 2}.get(MODE, 0)):
        mon.cmd("sendkey down")
    if MODE != "normal":
        mon.cmd(f'screendump "{OUT}/bootmenu-{MODE}.ppm"')
    mon.cmd("sendkey ret")  # the boot menu waits for a choice
    for i in range(1, 7):
        time.sleep(3)
        mon.cmd(f'screendump "{OUT}/splash{i}.ppm"')
    con.expect(r"root@localhost:~#", 300)
    con.run("stty -echo cols 500; export PS1='# ' SYSTEMD_PAGER=cat SYSTEMD_COLORS=0; dmesg -n 1")
    con.run("systemctl is-system-running --wait", 180)

    _, out = con.run("plymouth-set-default-theme; lsinitramfs /run/live/medium/live/initrd.img* | grep -c themes/lethe/")
    check("Lethe startup splash is in the initramfs", out.split()[0] == "lethe" and int(out.split()[-1]) >= 3, out)
    _, out = con.run("journalctl -k | grep 'mem auto-init'")
    check("kernel zeroes freed memory", "heap free:on" in out, out)
    rc, out = con.run("swapon --noheadings; test $(wc -l < /proc/swaps) = 1")
    check("no swap active", rc == 0, out)
    _, out = con.run("findmnt -no FSTYPE /run/live/medium")
    if MODE == "toram":
        check("system copied into RAM", out == "tmpfs", out)
    else:
        check("system is read from the stick, not copied first", out == "iso9660", out)
    _, out = con.run("uname -r")
    check("newer kernel from backports", not out.startswith("6.12."), out)
    # The stick itself (/dev/sdX) is expected; nothing else may be mounted.
    rc, out = con.run("findmnt -rno SOURCE,TARGET | grep -E '^/dev/(sd|vd|nvme)' | grep -v ' /run/live/medium$'")
    check("no host disk mounted", rc == 1, out)
    rc, out = con.run("test ! -e /proc/net/if_inet6")
    check("IPv6 disabled", rc == 0, out)
    _, out = con.run("cat /sys/class/net/e*/address")
    check("MAC is randomized", out and out != REAL_MAC, out)
    rc, out = con.run("systemctl is-active nftables NetworkManager tor@default lightdm lethe-apparmor lethe-wipe lethe-torstate lethe-stick lethe-onionfilter usbguard")
    check("services active", rc == 0, out)
    rc, out = con.run("systemctl --failed --no-legend")
    check("no failed units", not out, out)
    rc, out = con.run("for i in $(seq 180); do journalctl -u tor@default | grep -q 'Bootstrapped 100%' && break; sleep 2; done;"
                      " journalctl -u tor@default | grep -q 'Bootstrapped 100%'", 400)
    if rc:
        _, out = con.run("journalctl -u tor@default | tail -15")
    check("Tor bootstrapped", rc == 0, out)

    if MODE == "restricted":
        restricted(con, mon)
        mon.s.sendall(b"quit\n")
        qemu.wait(30)
        print(f"\n{sum(results)}/{len(results)} passed")
        sys.exit(0 if all(results) else 1)

    for helper in ("lethe-bridges --builtin", "lethe-portal 11"):
        rc, out = con.run(f"runuser -u user -- sudo -n /usr/local/sbin/{helper}")
        check(f"normal session refuses {helper.split()[0]}", rc != 0 and "restricted network" in out, out)

    _, out = con.run("id user")
    check("user has no sudo or debian-tor group", out and "sudo" not in out and "debian-tor" not in out, out)
    rc, out = con.run("runuser -u user -- sudo -n true")
    check("user cannot sudo", rc != 0, out)
    rc, out = con.run("runuser -u user -- sudo -n -l")
    check("user may only open/close the vault", "lethe-vault open" in out and "NOPASSWD: ALL" not in out, out)

    # A service on the "LAN" (the QEMU host) that the guest must not reach.
    lan = socket.create_server(("127.0.0.1", 0))
    lan_port = lan.getsockname()[1]
    threading.Thread(target=lambda: [c.sendall(b"LAN-BANNER") for c, _ in iter(lan.accept, None)], daemon=True).start()

    probe = ("import socket,sys,urllib.request as u\n"
             "def t(n,f):\n"
             "    try: r=f(); print(n,'OK',r)\n"
             "    except Exception as e: print(n,'ERR',type(e).__name__)\n"
             "def udp():\n"
             "    s=socket.socket(2,2); s.settimeout(8); s.sendto(bytes([27])+bytes(47),('162.159.200.1',123)); return len(s.recv(64))\n"
             "t('web',lambda:u.urlopen('https://check.torproject.org/api/ip',timeout=60).read().decode())\n"
             "t('dns',lambda:socket.gethostbyname('debian.org'))\n"
             "t('onion',lambda:socket.gethostbyname('duckduckgogg42xjoc72x3sjasowoarfbgcmvfimaftt6twagswzczad.onion'))\n"
             "t('udp',udp)\n"
             # connect() succeeds against Tor's local TransPort; only received data proves a LAN leak.
             f"t('lan',lambda:socket.create_connection(('10.0.2.2',{lan_port}),timeout=20).recv(64))\n")
    con.run(f"echo {probe.encode().hex()} | python3 -c 'import sys;sys.stdout.buffer.write(bytes.fromhex(sys.stdin.read()))' > /tmp/p.py")
    _, out = con.run("runuser -u user -- python3 /tmp/p.py", 200)
    check("web traffic exits through Tor", bool(re.search(r'web OK .*"IsTor":true', out)), out)
    check("DNS resolves through Tor", "dns OK" in out, out)
    check(".onion names map to virtual addresses", bool(re.search(r"onion OK 10\.(19[2-9]|2\d\d)\.", out)), out)
    check("direct UDP blocked", "udp ERR" in out, out)
    check("LAN unreachable", "LAN-BANNER" not in out and "lan " in out, out)

    # Relay list, to judge the packet capture.
    _, out = con.run("awk '$1==\"r\"{print $(NF-2)}' /var/lib/tor/cached-microdesc-consensus | tr '\\n' ' '")
    relays = set(out.split())

    # Desktop look and Tor shield.
    rc, out = con.run("for p in xfce4-panel plank; do pgrep -u user -x $p >/dev/null || echo missing $p; done;"
                      " pgrep -u user -af 'libwhiskermenu|libgenmon' | grep -c wrapper", 60)
    check("panel, menu, shield and dock running", "missing" not in out and out.split()[-1:] == ["3"], out)
    # The shield must follow the network, not the daemon.
    wait = "for i in $(seq 40); do runuser -u user -- lethe-tor-status | grep -q tor-{0}.svg && break; sleep 3; done; runuser -u user -- lethe-tor-status"
    _, out = con.run(wait.format("on"), 150)
    check("shield green when Tor really reaches the network", "tor-on.svg" in out, out)
    # Network card up and Tor running, but nothing gets out: an internet outage.
    con.run("nft insert rule inet lethe output meta skuid debian-tor drop")
    _, out = con.run(wait.format("off"), 150)
    check("shield red when the internet is gone", "tor-off.svg" in out, out)
    con.run("nft -f /etc/nftables.conf")
    _, out = con.run(wait.format("on"), 150)
    check("shield green again when it returns", "tor-on.svg" in out, out)
    _, out = con.run("systemctl stop tor@default; sleep 8; runuser -u user -- lethe-tor-status; systemctl start tor@default")
    check("shield red when Tor is stopped", "tor-off.svg" in out, out)
    con.run("export U='runuser -u user -- env DISPLAY=:0 XAUTHORITY=/home/user/.Xauthority HOME=/home/user XDG_RUNTIME_DIR=/run/user/1000'")
    time.sleep(10)
    mon.cmd(f'screendump "{OUT}/clean-desktop.ppm"')

    # Branding, the Tor address dialog, and no way out but restart and shut down.
    _, out = con.run(". /etc/os-release; echo $PRETTY_NAME; getent passwd user | cut -d: -f5")
    check("system calls itself Lethe", out.startswith("Lethe") and "Debian" not in out, out)
    rc, out = con.run("systemctl suspend")
    check("suspend is refused", rc != 0, out)
    rc, out = con.run("test $(readlink -f /usr/bin/xfce4-session-logout) = /usr/local/bin/lethe-gui")
    check("logout commands open the restart/shut down dialog", rc == 0, out)
    _, out = con.run("runuser -u user -- lethe-gui ip --print", 90)
    check("Tor icon can look up the exit address", bool(re.fullmatch(r"[0-9a-f.:]+ True", out)), out)
    con.run("$U /usr/local/bin/lethe-gui ip >/tmp/ip.log 2>&1 & true")
    time.sleep(15)
    mon.cmd(f'screendump "{OUT}/ip-dialog.ppm"')
    con.run("pkill -u user -f 'lethe-settings tor'")

    # Tor Browser.
    con.run("$U dbus-launch /usr/local/bin/tor-browser https://check.torproject.org >/tmp/tb.log 2>&1 & true")
    time.sleep(60)
    mon.cmd(f'screendump "{OUT}/desktop.ppm"')
    rc, out = con.run("pgrep -u user -f firefox.real >/dev/null || pgrep -u user -x firefox >/dev/null")
    if rc:
        _, out = con.run("tail -20 /tmp/tb.log")
    check("Tor Browser running", rc == 0, out)
    # A running process proves nothing: it must hold a connection to the system Tor.
    _, out = con.run("runuser -u user -- env DISPLAY=:7 XAUTHORITY=/run/user/1000/lethe-browser.xauth xwininfo -root -tree | grep -a -m1 -o 'Congratulations[^\"]*'", 120)
    check("Tor Browser loads pages through system Tor", "configured to use Tor" in out, out)
    con.run("B=$(pgrep -u user -f 'firefox.real https')")
    _, out = con.run("nsenter -t $B -n cat /proc/net/dev | awk -F: 'NR>2{print $1}' | tr -d ' '")
    check("sandboxed browser has no network card", out.split() == ["lo"], out)
    _, out = con.run("cd /proc/$B/root && echo home=$(ls -A home/user) run=$(ls run) sys=$(ls sys 2>/dev/null) vault=$(ls run/lethe-vault 2>/dev/null) x=$(ls tmp/.X11-unix); cd /root")
    check("sandboxed browser sees only its own folder", out == "home=tor-browser run=lethe-socks user sys= vault= x=X7", out)
    # Copy and paste between the two displays happens only when asked.
    _, out = con.run("echo from-desktop | timeout 20 $U xclip -i -selection clipboard >/dev/null; $U lethe-clip to-browser;"
                     " runuser -u user -- env DISPLAY=:7 XAUTHORITY=/run/user/1000/lethe-browser.xauth timeout 10 xclip -o -selection clipboard")
    check("copied text reaches Tor Browser only on request", out.endswith("from-desktop"), out)
    _, out = con.run("cat /proc/$(pgrep -u user -of 'tor-browser/Browser/firefox')/attr/current")
    check("Tor Browser is confined", out == "lethe-tor-browser (enforce)", out)
    _, out = con.run("journalctl -k -o cat | grep 'apparmor=\"DENIED\"' | grep -o 'operation=.*' | sort | uniq -c | head -15")
    print("     sandbox denials while browsing:", out or "none")
    rc, out = con.run("pgrep -u user -x tor")
    check("Tor Browser started no second tor", rc == 1, out)
    con.run("pkill -u user -f tor-browser")

    features(con, mon)

    # Vault on the second virtual disk.
    con.send("lethe-vault create /dev/vdb")
    con.expect(r"Type uppercase yes\):|\(Type 'yes'.*?\):|Are you sure\?.*?:", 30)
    con.send("YES")
    for prompt in ("Enter passphrase", "Verify passphrase", "Enter passphrase"):
        con.expect(prompt + r"[^:]*:", 60)
        con.send("correct-horse-battery")
    for prompt in ("Emergency passphrase", "Repeat it"):
        con.expect(prompt + r"[^:]*:", 60)
        con.send("burn-it-all")
    con.expect("Vault open at", 90)
    time.sleep(3)
    rc, out = con.run("runuser -u user -- touch /run/lethe-vault/kept && lethe-vault close && test ! -e /run/lethe-vault/kept")
    check("vault: create, write, close", rc == 0, out)
    con.send("runuser -u user -- sudo -n /usr/local/sbin/lethe-vault open /dev/vdb")
    con.expect("Confirm on this computer", 30)
    time.sleep(3)
    mon.cmd("sendkey shift-shift_r 3000")
    con.expect(r"Enter passphrase[^:]*:", 60)
    con.send("correct-horse-battery")
    con.expect("Vault open at", 90)
    time.sleep(3)
    rc, out = con.run("test -e /run/lethe-vault/kept")
    check("vault: user can reopen and file persisted", rc == 0, out)

    sandbox = ("import os\n"
               "open('/proc/self/attr/apparmor/current','w').write('changeprofile lethe-tor-browser')\n"
               "def t(p):\n"
               "    try: open(p).read(1); print(p,'READ')\n"
               "    except PermissionError: print(p,'DENIED')\n"
               "t('/etc/hostname'); t('/run/lethe-vault/kept'); t('/home/user/private')\n")
    con.run("echo secret > /home/user/private")
    con.run(f"echo {sandbox.encode().hex()} | python3 -c 'import sys;sys.stdout.buffer.write(bytes.fromhex(sys.stdin.read()))' > /tmp/s.py")
    _, out = con.run("python3 /tmp/s.py")
    check("a hijacked browser cannot read the vault or home files",
          "/etc/hostname READ" in out and "kept DENIED" in out and "private DENIED" in out, out)

    con.send("lethe-vault open /dev/vdb")
    con.expect(r"Enter passphrase[^:]*:", 60)
    con.send("burn-it-all")
    con.expect("No key available", 90)
    rc, out = con.run("echo correct-horse-battery | tr -d '\\n' | cryptsetup open --test-passphrase --key-file=- /dev/vdb", 120)
    check("vault: emergency passphrase destroys it for good", rc != 0, out)

    # Memory wipe. The marker is derived inside the guest, so it never crosses the console.
    seed = secrets.token_hex(8)
    marker = hashlib.sha256(seed.encode()).hexdigest().encode()
    derive = f"import hashlib;m=hashlib.sha256(b'{seed}').hexdigest()"
    con.run(f"python3 -c \"{derive};[open(p,'w').write(m*1000) for p in"
            " ('/home/user/secret','/etc/tor/bridges.d/marker','/var/cache/marker')]\"")
    con.run(f"python3 -c \"{derive};x=m*100000;import time;time.sleep(999)\" >/dev/null 2>&1 & true")
    time.sleep(5)
    before = dump_contains(mon, marker, f"{OUT}/ram")
    check("wipe test can see the secret before shutdown", before > 0, str(before))
    if END == "pull":
        mon.cmd("device_del stick")
    else:
        # As a user would: Ctrl+Alt+Del inside the desktop session, then pick in the dialog.
        mon.cmd("sendkey ctrl-alt-delete")
        time.sleep(5)
        mon.cmd(f'screendump "{OUT}/power-dialog.ppm"')
        mon.cmd("sendkey alt-r" if END == "restart" else "sendkey alt-s")
    for _ in range(120):
        try:
            con.expect(r"(?!)", 1)  # keep draining the console, or QEMU blocks on it
        except TimeoutError:
            pass
        if "(shutdown)" in mon.cmd("info status"):
            break
    after = dump_contains(mon, marker, f"{OUT}/ram")
    check(f"secret gone from RAM after {END} ({before} copies before)", after == 0, f"{after} copies left")
    mon.s.sendall(b"quit\n")
    qemu.wait(30)
finally:
    if qemu.poll() is None:
        qemu.kill()
    shutil.rmtree(socks, ignore_errors=True)

check("host disk byte-for-byte unchanged", hashlib.sha256(open(disk, "rb").read()).hexdigest() == disk_hash)

# Everything that left the machine.
bad, macs, tcp = set(), set(), 0
for frame in read_pcap(pcap):
    src = frame[6:12].hex(":")
    if src.startswith(("52:55:0a:00:02", "52:56:00:00:00:02")):  # QEMU's own gateway and DNS
        continue
    macs.add(src)
    kind = frame[12:14]
    if kind == b"\x08\x06":
        continue
    if kind != b"\x08\x00":
        bad.add(f"ethertype {kind.hex()} from {src} to {frame[:6].hex(':')} {frame[14:62].hex()}")
        continue
    ip = frame[14:]
    proto, dst = ip[9], socket.inet_ntoa(ip[16:20])
    sport, dport = struct.unpack("!HH", ip[(ip[0] & 15) * 4:][:4])
    if proto == 17 and (sport, dport) == (68, 67):
        continue
    if proto == 6 and dst in relays:
        tcp += 1
        continue
    bad.add(f"proto {proto} to {dst}:{dport}")
check(f"only Tor and DHCP on the wire ({tcp} packets to {len(relays)} known relays)", tcp > 0 and not bad, str(sorted(bad)[:20]))
check("hardware MAC never sent", REAL_MAC not in macs, str(macs))

print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
