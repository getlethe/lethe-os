#!/usr/bin/env python3
"""Mnemosyne's storage, against a copy of an ISO's partition table. Run as root on Debian
with python3-nacl:  mnemosyne_test.py HELPER ISO_HEAD ISO_SIZE"""
import json, os, struct, subprocess, sys

helper, head, iso_size = sys.argv[1], sys.argv[2], int(sys.argv[3])
disk, results = "/tmp/mnemo-disk.img", []
connections = "/etc/NetworkManager/system-connections"
os.makedirs(connections, exist_ok=True)
if os.path.exists("/run/lethe/mnemosyne-fails"):
    os.unlink("/run/lethe/mnemosyne-fails")
image = open(head, "rb").read()
with open(disk, "wb") as f:
    f.write(image)
    f.truncate(iso_size + (100 << 20))


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"\n     {detail}"))


def call(command, **request):
    done = subprocess.run(["python3", "-I", helper, command, "--disk", disk],
                          input=json.dumps(request), capture_output=True, text=True, timeout=120)
    try:
        return json.loads(done.stdout)
    except ValueError:
        return {"error": done.stderr[-600:]}


def raw(at, length):
    with open(disk, "rb") as f:
        f.seek(at)
        return f.read(length)


secret = {"title": "mail", "username": "me", "password": "hunter2-SECRET", "notes": "nötes"}
good = "correct horse battery"
r = call("status")
check("empty stick offers to create", r == {"state": "none"}, r)
r = call("create", passphrase="short", name="sam", entries=[])
check("short passphrase refused", "error" in r, r)
wifi = f"{connections}/home.nmconnection"
with open(wifi, "w") as f:
    f.write("[connection]\ntype=wifi\n[wifi-security]\npsk=wifi-SECRET-psk\n")
check("a name is required", "error" in call("create", passphrase=good, entries=[]))
r = call("create", passphrase=good, name="Sam", entries=[secret], keep_wifi=True)
check("create", r.get("wifi") == ["home"], r)
check("status finds it", call("status") == {"state": "found"})
check("second create refused", "error" in call("create", passphrase=good, name="x", entries=[]))
after = raw(0, len(image))
check("only partition entry 3 changed in the system area",
      after[:478] == image[:478] and after[494:] == image[494:] and after[478:494] != image[478:494])
kind = after[482]
start, count = struct.unpack("<II", after[486:494])
ends = [sum(struct.unpack("<II", image[446 + 16 * i + 8:462 + 16 * i])) for i in range(2)]
check("area lies after the system", kind == 0xDA and start >= max(ends) and count * 512 == 32 << 20, (kind, start, ends))
area = raw(start * 512, 32 << 20)
check("nothing readable on disk", not any(s in area for s in (b"hunter2", b"wifi-SECRET", b"mail", b"home")))
check("wrong passphrase refused", call("open", passphrase="wrong horse battery") == {"error": "Wrong passphrase."})
os.unlink(wifi)
r = call("login", passphrase=good, name="sam")
check("log in with name and passphrase (name not case sensitive)", r.get("name") == "Sam", r)
check("log in with another name refused", call("login", passphrase=good, name="eve") == {"error": "Wrong name or passphrase."})
check("name is not readable on disk", b"Sam" not in raw(start * 512, 32 << 20))
r = call("open", passphrase=good)
check("open returns the items", r.get("entries") == [secret], r)
check("open restores the Wi-Fi network", os.path.exists(wifi) and "wifi-SECRET-psk" in open(wifi).read()
      and os.stat(wifi).st_mode & 0o777 == 0o600)
check("Wi-Fi password is not handed to the program", "SECRET-psk" not in json.dumps(r), r)
two = [secret, dict(secret, title="bank")]
r = call("save", passphrase=good, entries=two, keep_wifi=False)
check("save keeps remembered Wi-Fi unless forgotten", r.get("wifi") == ["home"], r)
check("saved items come back", call("open", passphrase=good).get("entries") == two)
# A save cut short: wreck the newest copy (the second slot), the older one must still open.
with open(disk, "r+b") as f:
    f.seek(start * 512 + (16 << 20) + 100)
    f.write(b"\0" * 64)
r = call("open", passphrase=good)
check("a damaged newest copy falls back to the one before", r.get("entries") == [secret], r)
r = call("save", passphrase=good, entries=two, keep_wifi=False, forget_wifi=["home"])
check("forgetting Wi-Fi removes it", r.get("wifi") == [], r)
check("wrong passphrase cannot save", "error" in call("save", passphrase="wrong horse battery", entries=[]))
check("system area still untouched", raw(512, len(image) - 512) == image[512:])
check("name survives saving", call("open", passphrase=good).get("name") == "Sam")
check("wrong passphrase cannot delete", "error" in call("delete", passphrase="wrong horse battery"))
for _ in range(10):
    call("open", passphrase="wrong horse battery")
r = call("open", passphrase=good)
check("ten wrong tries lock it until restart", "Too many" in r.get("error", ""), r)
os.unlink("/run/lethe/mnemosyne-fails")  # the restart
r = call("delete", passphrase=good)
check("delete account", r == {"deleted": True}, r)
check("nothing is left, not even the partition entry",
      raw(0, len(image)) == image and not any(raw(start * 512, 32 << 20)) and call("status") == {"state": "none"})
os.unlink(disk)
if os.path.exists(wifi):
    os.unlink(wifi)
print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(not all(results))
