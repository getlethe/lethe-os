#!/usr/bin/env python3
"""The account screen, on a writable copy of a test ISO with room after it: create an
account, restart, log in.   test/login_test.py build-vm/test-arm64.iso"""
import os, shutil, struct, subprocess, sys, tempfile, time

source = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "boot_test.py")).read()
exec(source[:source.index("def features(")])  # Console, Monitor, check, connect

os.makedirs(OUT, exist_ok=True)
stick = f"{ROOT}/build-vm/login-stick.img"
shutil.copyfile(ISO, stick)
# The shipped (amd64) image has an MBR partition table, which the account is recorded in.
# The arm64 test image has none, so give the copy one shaped like amd64's.
with open(stick, "r+b") as f:
    if f.read(512)[510:] != b"\x55\xaa":
        f.seek(446)
        f.write(struct.pack("<B3sB3sII", 0x80, bytes(3), 0, bytes(3), 64, os.path.getsize(stick) // 512 - 64))
        f.seek(510)
        f.write(b"\x55\xaa")
os.truncate(stick, (os.path.getsize(stick) // (1 << 20) + 120) << 20)
PHRASE = "correct horse battery"


def boot():
    socks = tempfile.mkdtemp(dir="/tmp", prefix="sh-")
    qemu = subprocess.Popen([
        "qemu-system-aarch64", "-machine", "virt", "-accel", "hvf", "-cpu", "host", "-smp", "4", "-m", "4G",
        "-bios", "/opt/homebrew/share/qemu/edk2-aarch64-code.fd",
        "-device", "qemu-xhci", "-device", "usb-storage,drive=cd,id=stick,removable=on,bootindex=0",
        "-drive", f"if=none,id=cd,format=raw,file={stick}",
        "-netdev", "user,id=n", "-device", "virtio-net-pci,netdev=n,romfile=",
        "-device", "virtio-gpu-pci", "-device", "usb-kbd", "-device", "usb-tablet", "-display", "none",
        "-serial", f"unix:{socks}/serial,server=on,wait=off", "-monitor", f"unix:{socks}/monitor,server=on,wait=off"])
    con = Console(connect(f"{socks}/serial"), f"{OUT}/login-serial.log")
    mon = Monitor(connect(f"{socks}/monitor"))
    time.sleep(15)
    mon.cmd("sendkey ret")
    con.expect(r"root@localhost:~#", 300)
    con.run("stty -echo cols 500; export PS1='# '; dmesg -n 1")
    return qemu, con, mon


def type_text(mon, text):
    for c in text:
        mon.cmd("sendkey " + {" ": "spc"}.get(c, c))
        time.sleep(0.1)


def screen_up(con):
    rc, _ = con.run("timeout 120 sh -c 'until pgrep -f \"lethe-login$\" >/dev/null; do sleep 2; done'", 150)
    time.sleep(8)
    return rc == 0


for turn in ("sign up", "log in"):
    qemu, con, mon = boot()
    try:
        up = screen_up(con)
        mon.cmd(f'screendump "{OUT}/{turn.replace(" ", "-")}.ppm"')
        check(f"{turn}: the account screen is shown before the desktop",
              up and con.run("! pgrep -x xfce4-session")[0] == 0, con.run("journalctl -u lethe-login | tail -15")[1])
        type_text(mon, "sam")
        mon.cmd("sendkey tab")
        type_text(mon, PHRASE)
        if turn == "sign up":
            mon.cmd("sendkey tab")
            type_text(mon, PHRASE)
        mon.cmd("sendkey ret")
        rc, out = con.run("timeout 90 sh -c 'until pgrep -x xfce4-session >/dev/null; do sleep 2; done'", 120)
        time.sleep(15)
        mon.cmd(f'screendump "{OUT}/{turn.replace(" ", "-")}-desktop.ppm"')
        check(f"{turn}: the desktop follows", rc == 0, con.run("journalctl -u lethe-login -u lightdm | tail -15")[1])
        rc, out = con.run("test -e /run/lethe/lock-set && echo '{}' | /usr/local/sbin/lethe-mnemosyne status")
        check(f"{turn}: account on the stick and screen lock set", rc == 0 and "found" in out, out)
        con.run("sync")
    finally:
        mon.s.sendall(b"quit\n")
        qemu.wait(30)

os.unlink(stick)
print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
