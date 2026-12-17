#!/usr/bin/python3
"""Run at build time: point menu entries and file types of risky programs at lethe-box."""
import pathlib

SOURCE, TARGET = pathlib.Path("/usr/share/applications"), pathlib.Path("/usr/local/share/applications")
BOXED = {"atril": "pdf", "mpv": "media", "thunderbird": "mail",
         "libreoffice-writer": "office --writer", "libreoffice-calc": "office --calc",
         "libreoffice-startcenter": "office", "org.onionshare.OnionShare": "share"}

TARGET.mkdir(parents=True, exist_ok=True)
for name, kind in BOXED.items():
    lines, main = [], False
    for line in (SOURCE / f"{name}.desktop").read_text().splitlines():  # a missing one fails the build
        if line.startswith("["):
            main = line == "[Desktop Entry]"
        if not main or line.startswith(("TryExec=", "DBusActivatable=", "Actions=")):
            continue
        lines.append(f"Exec=lethe-box {kind} %f" if line.startswith("Exec=") else line)
    (TARGET / f"{name}.desktop").write_text("\n".join(lines) + "\n")
# The sign-in browser is only for lethe-box portal: no menu entry, no file types.
(TARGET / "firefox-esr.desktop").write_text("[Desktop Entry]\nType=Application\nName=Firefox\nHidden=true\n")
