<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/banner-dark.svg">
    <img src="docs/img/banner-light.svg" alt="Lethe" width="460">
  </picture>
</p>

<p align="center"><b>An amnesic Debian 13 live system. It runs from RAM, sends everything through Tor, and forgets when you shut down.</b></p>

<p align="center">
  <img alt="Debian 13" src="https://img.shields.io/badge/Debian-13-a81d33?style=flat-square">
  <img alt="Tor only" src="https://img.shields.io/badge/network-Tor_only-7d4698?style=flat-square">
  <img alt="Runs in RAM" src="https://img.shields.io/badge/storage-RAM_only-4fd0c4?style=flat-square">
  <img alt="Not audited" src="https://img.shields.io/badge/security_audit-none-lightgrey?style=flat-square">
</p>

<p align="center">
  <a href="#what-you-get">Features</a> ·
  <a href="#see-it">Screenshots</a> ·
  <a href="#get-started">Get started</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#build">Build</a> ·
  <a href="#the-details">Details</a> ·
  <a href="#limits">Limits</a>
</p>

> [!IMPORTANT]
> **Not audited.** Lethe is a young, independent project, built for everyday private use: browsing, documents and passwords that leave no trace. It has not had the years of outside review that [Tails](https://tails.net) has. If your safety depends on it, use Tails. See [Limits](#limits) and [What Lethe does not stop](#what-lethe-does-not-stop).

<p align="center">
  <img src="docs/img/clean-desktop.png" alt="The Lethe desktop" width="760">
</p>

## What you get

<table>
  <tr>
    <td width="33%" valign="top"><h3>Tor only</h3>The firewall drops everything except Tor (DHCP aside). DNS goes through Tor. A program that tries to go around it gets nothing.</td>
    <td width="33%" valign="top"><h3>Leaves no trace</h3>Runs from RAM, no swap. Restart or Shut down erases the session, and pulling the stick wipes and powers off.</td>
    <td width="33%" valign="top"><h3>Sealed-off apps</h3>Tor Browser, documents, media, pictures, office files and archives each run on a screen of their own and see only a few folders.</td>
  </tr>
  <tr>
    <td valign="top"><h3>Mnemosyne</h3>Optional encrypted vault for passwords, notes and Wi-Fi networks that survive a restart. Argon2id and XChaCha20-Poly1305.</td>
    <td valign="top"><h3>Hard to fool</h3>Turning off a protection needs both Shift keys or a held right mouse button. Programs cannot fake that.</td>
    <td valign="top"><h3>Its own apps</h3>Files, Archives, Wi-Fi, Sound, Text Editor, Pictures, Screenshot, Metadata Cleaner and Settings, written for Lethe.</td>
  </tr>
</table>

## See it

<table>
  <tr>
    <td width="50%"><img src="docs/img/bootmenu.png" alt="Boot menu"><br><sub><b>Boot menu.</b> Nothing is remembered. The menu waits for your choice.</sub></td>
    <td width="50%"><img src="docs/img/desktop.png" alt="Tor Browser"><br><sub><b>Tor Browser.</b> Sealed off, with a connection only into Tor.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/ip-dialog.png" alt="Your Tor address"><br><sub><b>Your Tor address.</b> Click the Tor icon in the top bar.</sub></td>
    <td><img src="docs/img/privacy.png" alt="Privacy settings"><br><sub><b>Privacy.</b> USB, camera, microphone and typing rhythm.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/lethe-files.png" alt="Files"><br><sub><b>Files.</b> Our own file manager. It never mounts drives by itself.</sub></td>
    <td><img src="docs/img/power-dialog.png" alt="End this session"><br><sub><b>End this session.</b> The only choices are Restart and Shut down. Both erase it.</sub></td>
  </tr>
</table>

<sub>Screenshots are from the arm64 test image.</sub>

## Get started

You need a USB stick (it is erased) and a computer. 8 GB of RAM is comfortable.

**1. Get the image.** See [Build](#build). The result is `lethe-amd64.iso` and a `.sha256` file.

**2. Write it to the stick.** On Windows, double-click `scripts/windows/Flash Lethe.bat`. Choose **download the latest release** or **build it on this PC** (needs WSL with Debian 13), pick the stick, and confirm. It shows the time taken and an estimate of the time left, lists only USB disks that are not your system disk, and checks what it wrote. On a Mac, open **Lethe Flasher**: pick the stick, confirm, type your password once. It writes, checks what it wrote, and closes itself. Or from a terminal:

    sudo /bin/sh scripts/flash.sh /dev/diskN

`diskN` is the stick, shown by `diskutil list external physical`. On Linux use `dd` or balenaEtcher.

> [!WARNING]
> Writing the image **erases the whole stick.** Check the disk number twice.

**3. Boot it.** Pick the stick in your computer's boot menu, then **Lethe** in Lethe's own menu. Laptop keyboard dead? Try the **keyboard fix** entry. If it won't start, turn Secure Boot off.

## How it works

```mermaid
flowchart LR
    S[USB stick] -->|read as needed| R[(RAM)]
    R --> D[Desktop and apps]
    D --> B[Sandboxed Tor Browser and viewers]
    D --> F{{Firewall: drop all but Tor}}
    B --> F
    F --> T((Tor))
    T --> N[Internet]
    D -. optional .-> V[(Mnemosyne vault on the stick)]
```

Everything lives in RAM. The system is read from the stick as needed, and the only thing Lethe keeps on it is the Mnemosyne area, if you make an account. Restart and Shut down wipe RAM.

## Build

On an Apple Silicon Mac (uses a local Debian VM):

    scripts/vm.sh start
    scripts/vm.sh build ARCH=amd64
    scripts/vm.sh ssh 'cat /var/tmp/lethe-amd64/*.iso' > lethe-amd64.iso
    scripts/vm.sh stop

On Debian 13, as root: `ARCH=amd64 ./build.sh`.

The image is written to the stick as described in [Get started](#get-started).

## Use

- The only ways to end a session are **Restart** and **Shut down** (power icon,
  top right). Both erase it.
- Click the Tor icon to see your exit address.
- Two wallpapers: right-click the desktop, then *Desktop Settings*.

- Boot menu: pick **Lethe**. The menu waits for your choice. The system is read from
  the stick as needed, so keep it in: **pulling it wipes and powers off.** The
  **load into RAM** entry copies everything first (slower to start, faster after).
  Laptop keyboard dead? Try the **keyboard fix** entry. 8 GB of RAM is comfortable.
- **Clock:** nothing syncs time outside Tor. If Tor cannot connect because the clock
  is wrong, Lethe corrects it from what Tor receives.
- **Vault (optional):** run `sudo lethe-vault create /dev/sdXN` on a spare partition and
  confirm on the keyboard. **This erases that partition.** Later:
  `sudo lethe-vault open /dev/sdXN` and `sudo lethe-vault close`.
- **Updates:** nothing updates itself. Rebuild to get security fixes. For a new
  Tor Browser release: `TB_VERSION=x.y.z ./build.sh`.

## The details

Tap a heading to open it.

<details>
<summary><b>Lethe's own programs</b></summary>

Files, Archives, Sound, Wi-Fi, Text Editor, Pictures, Screenshot (Print Screen key), Metadata Cleaner (over mat2),
Lethe Settings (Tor address, privacy, bridges, sign-in page) and Mnemosyne.

</details>

<details>
<summary><b>Account</b></summary>

At start-up Lethe offers to create an account: a name and a passphrase. It is kept,
encrypted, on the stick until you delete it in Mnemosyne ("Delete account"). Logging in
restores your Wi-Fi and uses the same passphrase for the screen lock. You can continue
without logging in; then nothing saved is read. The account protects the saved data,
not the computer.

</details>

<details>
<summary><b>Sandboxes</b></summary>

Tor Browser, documents, media, pictures, office files, archives, Thunderbird, OnionShare
and the sign-in page each run on a screen of their own and see only a few folders.
Only Thunderbird, OnionShare and Tor Browser can reach Tor; the sign-in page browser
reaches the network directly. To copy text in or out, use Lethe Settings, Privacy.

</details>

<details>
<summary><b>Mnemosyne: what survives a restart</b></summary>

Passwords, notes and (if you tick it) Wi-Fi networks, encrypted in a 32 MiB area of
the Lethe stick, after the system. Argon2id and XChaCha20-Poly1305 from libsodium.
Lethe asks for the passphrase at login once something is saved.

- A forgotten passphrase cannot be recovered. Flashing the stick again erases the data.
- Anyone holding the stick can see that it has such an area, not what is in it.
- Press **Save**. Unsaved changes are lost at shutdown.

</details>

<details>
<summary><b>Lethe Settings: privacy</b></summary>

- **USB:** drives plugged in after boot work. Keyboards, network cards and other
  devices are refused until you allow them.
- These switches fence in Tor Browser. Any other program you run can flip them.
- **Camera and microphone:** off until switched on.
- **Typing rhythm:** optional random delay on every key.
- **Confirm by hand:** switching a protection off (USB, camera, microphone, typing
  scrambler) needs both Shift keys, or the right mouse button held 5 seconds. Programs
  cannot fake that. Do it only when you started the change yourself.
- **Broadcom BCM4360/4352 Wi-Fi:** uses Broadcom's closed `wl` driver, built into the
  amd64 image if it compiles. It does not load with Secure Boot on.
- **Lock screen (Super+L):** you choose a password the first time. Unlocking needs a
  real keyboard.
- **Vault extras:** save Wi-Fi networks and bookmarks into the vault; they return when
  you open it. An optional **emergency passphrase**, chosen at `create`, destroys the
  vault when typed at `open`. There is no undo. A copy of the stick made earlier is not
  affected, and someone examining the vault can tell such a passphrase exists.

</details>

## Limits

> [!WARNING]
> Read this before you rely on Lethe.

**What Lethe does not stop**

- **Someone who gets hold of the stick** can change the system on it. Only the first boot
  stages are signed. Check a stick on a trusted computer with `scripts/verify-stick.sh`.
- **A program that takes over your desktop session** can see your other windows, including
  the sandbox windows, and what you type into them.
- **Passphrases typed inside the session** (Mnemosyne, the vault) are visible to such a
  program. The start-up screen is not: nothing of yours is running then.
- **The build machine** (`build-vm/`) trusts anyone who can run programs as you on the Mac.
- A release key (`scripts/sign.sh`) detects a swapped image, not a compromised build.

**Other limits**

- Not audited. For serious risk, use [Tails](https://tails.net).
- The RAM wipe needs a clean shutdown. Restart, shut down and pulling the stick do
  one; cutting power does not.
- It cannot protect against hostile firmware, hardware keyloggers, or anyone who
  has root on the running system.
- DHCP leaves outside Tor in every session. So does the sign-in page browser, which
  runs only in the "restricted network" boot entry and shows your real address.
- Bridges (obfs4 only, same boot entry) get past many Tor blocks and disguise Tor
  use. They are no guarantee.
- A wrong clock is corrected from data Tor receives. A hostile first hop could feed
  a wrong date, never one older than the image.
- Tor Browser runs sealed off: no network except a socket into Tor, no files but its
  own folder (downloads land in `tor-browser/Browser/Downloads`), and a display of its
  own, so it cannot read or fake typing in other windows. Copy and paste across that
  line only through the **Lethe Settings** window.
- Updates arrive only by building a new image: `scripts/vm.sh iso`.
- LAN devices, IPv6 and non-DNS UDP do not work, on purpose.

<details>
<summary><b>Test</b></summary>

    scripts/vm.sh build ARCH=arm64 TEST=1
    scripts/vm.sh ssh 'cat /var/tmp/lethe-arm64/*.iso' > build-vm/test-arm64.iso
    test/boot_test.py build-vm/test-arm64.iso

The test boots the ISO, captures every packet, dumps RAM after shutdown, and
checks that a fake host disk is unchanged. It covers the arm64 image only.
`TEST=1` adds a root serial console: never ship such an image.

</details>

## Project layout

| Path | What is in it |
|---|---|
| `config/` | The live-build configuration: package list, files copied into the system, boot menu, and build hooks |
| `config/includes.chroot_after_packages/usr/local/` | Lethe's own programs and system scripts |
| `scripts/` | `vm.sh` (build VM), `flash.sh` and the Flasher, `sign.sh`, `verify-stick.sh` |
| `test/` | Boot tests that run the image in QEMU |
| `design/` | Logo, wallpapers and their sources |
| `docs/img/` | Images used by this page |

## License

Lethe is free software under the [GNU General Public License v3.0](LICENSE). The Debian packages in the image keep their own licenses.
