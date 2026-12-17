# Lethe Live

An amnesic Debian 13 live system: runs from RAM, sends traffic only through Tor.

## Build

On an Apple Silicon Mac (uses a local Debian VM):

    scripts/vm.sh start
    scripts/vm.sh build ARCH=amd64
    scripts/vm.sh ssh 'cat /var/tmp/lethe-amd64/*.iso' > lethe-amd64.iso
    scripts/vm.sh stop

On Debian 13, as root: `ARCH=amd64 ./build.sh`.

Write the ISO to a USB stick with `dd` or balenaEtcher. This erases the stick.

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

## Lethe's own programs

Files, Archives, Sound, Wi-Fi, Text Editor, Pictures, Screenshot (Print Screen key), Metadata Cleaner (over mat2),
Lethe Settings (Tor address, privacy, bridges, sign-in page) and Mnemosyne.

## Account

At start-up Lethe offers to create an account: a name and a passphrase. It is kept,
encrypted, on the stick until you delete it in Mnemosyne ("Delete account"). Logging in
restores your Wi-Fi and uses the same passphrase for the screen lock. You can continue
without logging in; then nothing saved is read. The account protects the saved data,
not the computer.

## Sandboxes

Tor Browser, documents, media, pictures, office files, archives, Thunderbird, OnionShare
and the sign-in page each run on a screen of their own and see only a few folders.
Only Thunderbird, OnionShare and Tor Browser can reach Tor; the sign-in page browser
reaches the network directly. To copy text in or out, use Lethe Settings, Privacy.

## What Lethe does not stop

- **Someone who gets hold of the stick** can change the system on it. Only the first boot
  stages are signed. Check a stick on a trusted computer with `scripts/verify-stick.sh`.
- **A program that takes over your desktop session** can see your other windows, including
  the sandbox windows, and what you type into them.
- **Passphrases typed inside the session** (Mnemosyne, the vault) are visible to such a
  program. The start-up screen is not: nothing of yours is running then.
- **The build machine** (`build-vm/`) trusts anyone who can run programs as you on the Mac.
- A release key (`scripts/sign.sh`) detects a swapped image, not a compromised build.

## Mnemosyne: what survives a restart

Passwords, notes and (if you tick it) Wi-Fi networks, encrypted in a 32 MiB area of
the Lethe stick, after the system. Argon2id and XChaCha20-Poly1305 from libsodium.
Lethe asks for the passphrase at login once something is saved.

- A forgotten passphrase cannot be recovered. Flashing the stick again erases the data.
- Anyone holding the stick can see that it has such an area, not what is in it.
- Press **Save**. Unsaved changes are lost at shutdown.

## Lethe Settings: privacy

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

## Limits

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

## Test

    scripts/vm.sh build ARCH=arm64 TEST=1
    scripts/vm.sh ssh 'cat /var/tmp/lethe-arm64/*.iso' > build-vm/test-arm64.iso
    test/boot_test.py build-vm/test-arm64.iso

The test boots the ISO, captures every packet, dumps RAM after shutdown, and
checks that a fake host disk is unchanged. It covers the arm64 image only.
`TEST=1` adds a root serial console: never ship such an image.
