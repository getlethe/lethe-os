#!/bin/sh
# Double-click: shows the external disks and asks which one. Nothing is preset.
diskutil list external physical
printf 'Disk to ERASE (such as /dev/disk4): '
read -r disk
sudo "$(dirname "$0")/flash.sh" "$disk"
