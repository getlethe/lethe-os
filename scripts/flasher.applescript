-- Lethe Flasher: pick a USB stick, confirm, write the image, verify it.
-- Build: osacompile -o "Lethe Flasher.app" scripts/flasher.applescript
on run
	set root to do shell script "dirname " & quoted form of (POSIX path of (path to me))
	set flashScript to root & "/scripts/flash.sh"
	set iso to root & "/lethe-amd64.iso"
	try
		do shell script "test -f " & quoted form of flashScript
	on error
		display alert "Keep Lethe Flasher inside the project folder." as critical
		return
	end try
	try
		do shell script "test -f " & quoted form of iso
	on error
		set iso to POSIX path of (choose file with prompt "Choose the Lethe image (.iso)")
	end try
	-- external physical disks only, one line each: "/dev/diskN  name, size"
	set listing to "diskutil list external physical | awk '/^\\/dev\\/disk/{print $1}' | while read d; do " & ¬
		"n=$(diskutil info $d | awk -F': +' '/Media Name/{print $2}'); " & ¬
		"z=$(diskutil info $d | awk -F': +' '/Disk Size/{print $2}' | awk '{print $1\" \"$2}'); " & ¬
		"echo \"$d   $n, $z\"; done"
	repeat
		set found to paragraphs of (do shell script listing)
		if found is not {} and found is not {""} then exit repeat
		display dialog "No USB stick found. Plug it in, then press Look again." buttons {"Quit", "Look again"} default button "Look again" cancel button "Quit" with title "Lethe Flasher"
	end repeat
	set choice to choose from list found with title "Lethe Flasher" with prompt "Which stick? It will be erased."
	if choice is false then return
	set disk to word 1 of (do shell script "echo " & quoted form of (item 1 of choice) & " | awk '{print $1}' | sed 's|/dev/||'")
	set device to "/dev/" & disk
	display dialog "Erase this stick and put Lethe on it?" & return & return & (item 1 of choice) & return & return & "Everything on it is lost and cannot be recovered." buttons {"Cancel", "Erase and flash"} default button "Cancel" cancel button "Cancel" with icon caution with title "Lethe Flasher"

	-- macOS lets Terminal write to a stick but not this app, so hand over to it. One
	-- password there; the window closes itself after a verified write, and stays on a failure.
	set work to do shell script "mktemp -d /tmp/lethe-flash.XXXXXX"
	set cmd to work & "/flash.command"
	set runFlash to "sudo env LETHE_CONFIRMED=" & device & " /bin/sh " & quoted form of flashScript & " " & device & " " & quoted form of iso
	set closer to "perl -MPOSIX -e 'fork and exit; POSIX::setsid(); sleep 2; exec \"osascript\", \"-e\", qq(tell application \"Terminal\" to close (every window whose tty of selected tab is \"$ARGV[0]\"))' \"$t\" </dev/null >/dev/null 2>&1"
	set body to "#!/bin/sh" & linefeed & "t=$(tty)" & linefeed & "echo 'Type your Mac password to flash " & device & ".'" & linefeed & ¬
		"if " & runFlash & "; then" & linefeed & "	echo 'Closing in 5 seconds.'; sleep 5" & linefeed & "	" & closer & linefeed & ¬
		"else" & linefeed & "	echo; echo 'Flashing FAILED. Do not use this stick.'" & linefeed & "fi" & linefeed
	do shell script "printf %s " & quoted form of body & " > " & quoted form of cmd & "; chmod +x " & quoted form of cmd & "; open " & quoted form of cmd
end run
