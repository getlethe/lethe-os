# Lethe Flasher for Windows.
#   1. Download the latest release, or build the image on this PC (needs WSL with Debian 13).
#   2. Write it to a USB stick and check what was written.
# Start it with "Flash Lethe.bat". It asks for administrator rights because raw disk
# writes need them. Only USB disks that are not the system disk are offered.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) {
    Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`""
    exit
}

$Repo = 'getlethe/lethe-os'
$Chunk = 4MB
$Root = Split-Path (Split-Path $PSScriptRoot)
$Work = Join-Path $env:USERPROFILE 'Downloads\Lethe'

# ---------- window ----------
$form = New-Object Windows.Forms.Form
$form.Text = 'Lethe Flasher'
$form.Size = New-Object Drawing.Size(600, 600)
$form.StartPosition = 'CenterScreen'
$form.FormBorderStyle = 'FixedDialog'
$form.MaximizeBox = $false

function Add-Control($ctl, $x, $y, $w, $h) {
    $ctl.Location = New-Object Drawing.Point($x, $y)
    $ctl.Size = New-Object Drawing.Size($w, $h)
    $form.Controls.Add($ctl)
    return $ctl
}
$grey = [Drawing.Color]::FromArgb(90, 90, 90)

$null = Add-Control (New-Object Windows.Forms.Label -Property @{ Text = '1. Where does the image come from?' ; Font = (New-Object Drawing.Font('Segoe UI', 10, [Drawing.FontStyle]::Bold)) }) 20 14 540 22
$rbRelease = Add-Control (New-Object Windows.Forms.RadioButton -Property @{ Text = 'Download the latest release, then flash'; Checked = $true }) 24 42 540 22
$null = Add-Control (New-Object Windows.Forms.Label -Property @{ Text = 'Fastest. About 2.3 GB: roughly 5 to 20 minutes, depending on your internet.'; ForeColor = $grey }) 44 64 520 20
$rbBuild = Add-Control (New-Object Windows.Forms.RadioButton -Property @{ Text = 'Build it on this PC, then flash' }) 24 92 540 22
$null = Add-Control (New-Object Windows.Forms.Label -Property @{ Text = 'Builds from this folder inside WSL (Debian 13). Roughly 20 to 60 minutes the first time. Needs about 25 GB free.'; ForeColor = $grey }) 44 114 540 34
$linkFile = Add-Control (New-Object Windows.Forms.LinkLabel -Property @{ Text = 'Use an image file I already have...' }) 44 150 520 20

$null = Add-Control (New-Object Windows.Forms.Label -Property @{ Text = '2. Which stick? It will be erased.'; Font = (New-Object Drawing.Font('Segoe UI', 10, [Drawing.FontStyle]::Bold)) }) 20 184 540 22
$list = Add-Control (New-Object Windows.Forms.ComboBox -Property @{ DropDownStyle = 'DropDownList' }) 24 210 440 24
$look = Add-Control (New-Object Windows.Forms.Button -Property @{ Text = 'Look again' }) 474 208 90 26
$sure = Add-Control (New-Object Windows.Forms.CheckBox -Property @{ Text = 'I understand everything on this stick will be lost for good.' }) 24 244 540 24
$go = Add-Control (New-Object Windows.Forms.Button -Property @{ Text = 'Start'; Enabled = $false }) 24 278 430 38
$cancelBtn = Add-Control (New-Object Windows.Forms.Button -Property @{ Text = 'Cancel'; Enabled = $false }) 464 278 100 38

$bar = Add-Control (New-Object Windows.Forms.ProgressBar -Property @{ Minimum = 0; Maximum = 1000 }) 24 336 540 24
$status = Add-Control (New-Object Windows.Forms.Label -Property @{ Text = 'Ready.' }) 24 368 540 60
$elapsed = Add-Control (New-Object Windows.Forms.Label -Property @{ Text = ''; ForeColor = $grey }) 24 432 540 20
$note = Add-Control (New-Object Windows.Forms.Label -Property @{ Text = 'Keep the stick plugged in until it says Done. The stick is erased only after the image is ready.'; ForeColor = $grey }) 24 460 540 40

$script:fileIso = ''
$script:sticks = @()
$script:cancel = $false
$script:run = [Diagnostics.Stopwatch]::StartNew()
$script:ph = @{ Name = ''; Start = 0.0; End = 1.0; Watch = [Diagnostics.Stopwatch]::StartNew() }

# ---------- progress and time ----------
function Fmt([double]$s) {
    if ($s -lt 0 -or [double]::IsNaN($s) -or [double]::IsInfinity($s)) { return '...' }
    $t = [TimeSpan]::FromSeconds([math]::Round($s))
    if ($t.TotalHours -ge 1) { return ('{0}h {1:00}m' -f [int][math]::Floor($t.TotalHours), $t.Minutes) }
    if ($t.TotalMinutes -ge 1) { return ('{0}m {1:00}s' -f [int][math]::Floor($t.TotalMinutes), $t.Seconds) }
    return ('{0}s' -f [int]$t.TotalSeconds)
}

function Begin-Phase($name, $start, $end) {
    $script:ph = @{ Name = $name; Start = $start; End = $end; Watch = [Diagnostics.Stopwatch]::StartNew() }
}

# $done and $total are bytes (for the rate and the time left); pass $total 0 when unknown.
function Report($done, $total, $extra = '') {
    if ($script:cancel) { throw 'Cancelled.' }
    $ph = $script:ph
    $f = 0.0
    if ($total -gt 0) { $f = [math]::Min([double]$done / [double]$total, 1.0) }
    $overall = $ph.Start + ($ph.End - $ph.Start) * $f
    $bar.Value = [int][math]::Min(1000, [math]::Max(0, $overall * 1000))
    $line = $ph.Name
    if ($total -gt 0) { $line += (': {0}%' -f [int](100 * $f)) }
    $sec = $ph.Watch.Elapsed.TotalSeconds
    if ($sec -gt 3 -and $done -gt 0 -and $total -gt 1MB) {
        $rate = [double]$done / $sec
        $line += (' - {0:N1} MB/s - about {1} left' -f ($rate / 1MB), (Fmt (($total - $done) / $rate)))
    }
    $status.Text = $line + $extra
    $elapsed.Text = 'Time so far: ' + (Fmt $script:run.Elapsed.TotalSeconds)
    [Windows.Forms.Application]::DoEvents()
}

function Get-Sha([string]$path) {
    $sha = [Security.Cryptography.SHA256]::Create()
    $buf = New-Object byte[] $Chunk
    $size = (Get-Item $path).Length
    $fs = [IO.File]::OpenRead($path)
    try {
        $done = 0
        while (($n = $fs.Read($buf, 0, $buf.Length)) -gt 0) {
            [void]$sha.TransformBlock($buf, 0, $n, $null, 0)
            $done += $n
            Report $done $size
        }
    } finally { $fs.Dispose() }
    [void]$sha.TransformFinalBlock((New-Object byte[] 0), 0, 0)
    return ([BitConverter]::ToString($sha.Hash) -replace '-', '').ToLower()
}

# ---------- disks ----------
function Get-Sticks {
    $out = @()
    foreach ($d in Get-Disk) {
        if ($d.BusType -ne 'USB' -or $d.IsSystem -or $d.IsBoot) { continue }
        $gb = [math]::Round($d.Size / 1GB, 1)
        $out += [pscustomobject]@{ Number = $d.Number; Size = $d.Size; Sector = [int]$d.LogicalSectorSize; Text = "Disk $($d.Number)   $($d.FriendlyName), $gb GB" }
    }
    return $out
}

function Refresh-List {
    $script:sticks = @(Get-Sticks)
    $list.Items.Clear()
    foreach ($s in $script:sticks) { [void]$list.Items.Add($s.Text) }
    if ($script:sticks.Count -gt 0) { $list.SelectedIndex = 0; $status.Text = 'Ready.' }
    else { $status.Text = 'No USB stick found. Plug it in, then press Look again.' }
}

function Update-Go {
    $ok = $sure.Checked -and $list.SelectedIndex -ge 0
    if ($script:fileIso -ne '' -and -not (Test-Path $script:fileIso)) { $ok = $false }
    $go.Enabled = $ok
}

# ---------- 1a. download the latest release ----------
function Get-Release {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $hdr = @{ 'User-Agent' = 'lethe-flasher' }
    Begin-Phase 'Looking for the latest release' 0.0 0.01
    Report 0 0
    try { $rel = Invoke-RestMethod -Uri "https://api.github.com/repos/$Repo/releases/latest" -Headers $hdr }
    catch { throw 'No published release was found. Choose "Build it on this PC", or try again later.' }
    $isoAsset = $rel.assets | Where-Object { $_.name -eq 'lethe-amd64.iso' } | Select-Object -First 1
    $sumAsset = $rel.assets | Where-Object { $_.name -eq 'lethe-amd64.iso.sha256' } | Select-Object -First 1
    if (-not $isoAsset -or -not $sumAsset) { throw 'The latest release has no lethe-amd64.iso with a lethe-amd64.iso.sha256 file. Not using it.' }

    $dir = Join-Path $Work $rel.tag_name
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $iso = Join-Path $dir 'lethe-amd64.iso'
    Invoke-WebRequest -Uri $sumAsset.browser_download_url -OutFile "$iso.sha256" -Headers $hdr -UseBasicParsing
    $want = ((Get-Content "$iso.sha256" -TotalCount 1) -split '\s+')[0].ToLower()

    if (Test-Path $iso) {
        Begin-Phase 'Checking the copy you already downloaded' 0.01 0.05
        if ((Get-Sha $iso) -eq $want) { return $iso }
        Remove-Item $iso -Force
    }

    Begin-Phase 'Downloading' 0.01 0.50
    $req = [Net.HttpWebRequest]::Create($isoAsset.browser_download_url)
    $req.UserAgent = 'lethe-flasher'
    $req.ReadWriteTimeout = 60000
    $resp = $req.GetResponse()
    $total = $resp.ContentLength
    if ($total -le 0) { $total = [long]$isoAsset.size }
    $in = $resp.GetResponseStream()
    $out = [IO.File]::Create("$iso.part")
    try {
        $buf = New-Object byte[] 1MB
        $done = 0
        $tick = 0
        while (($n = $in.Read($buf, 0, $buf.Length)) -gt 0) {
            $out.Write($buf, 0, $n)
            $done += $n
            if ($script:ph.Watch.ElapsedMilliseconds - $tick -gt 300) { Report $done $total; $tick = $script:ph.Watch.ElapsedMilliseconds }
        }
        Report $done $total
    } catch {
        $out.Dispose(); $in.Dispose(); $resp.Close()
        Remove-Item "$iso.part" -Force -ErrorAction SilentlyContinue
        throw
    }
    $out.Dispose(); $in.Dispose(); $resp.Close()
    Move-Item -Force "$iso.part" $iso
    return $iso
}

# ---------- 1b. build it here, inside WSL ----------
$StageText = @{
    'bootstrap' = 'Getting the base system'
    'chroot' = 'Preparing the system'
    'chroot_install-packages' = 'Installing packages (the longest step)'
    'chroot_hooks' = 'Setting up Lethe'
    'binary' = 'Making the image'
    'binary_rootfs' = 'Compressing the system'
    'binary_iso' = 'Writing the image file'
}
# Stage name, and roughly how far through the whole build it is. These are estimates.
$StageAt = @(
    @('bootstrap', 0.00), @('chroot', 0.07), @('chroot_install-packages', 0.12),
    @('chroot_includes_after_packages', 0.58), @('chroot_hooks', 0.60),
    @('binary', 0.72), @('binary_rootfs', 0.78), @('binary_iso', 0.92), @('binary_checksums', 0.96)
)

function Read-Shared([string]$path) {
    if (-not (Test-Path $path)) { return '' }
    $fs = [IO.File]::Open($path, 'Open', 'Read', 'ReadWrite')
    try { $sr = New-Object IO.StreamReader($fs); return $sr.ReadToEnd() } finally { $fs.Dispose() }
}

function Build-Here {
    Begin-Phase 'Checking this PC' 0.0 0.01
    Report 0 0
    if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
        throw "WSL is not installed. In an administrator PowerShell run:  wsl --install -d Debian`r`nRestart, finish Debian's first-time setup, then run this again."
    }
    $oldEnc = [Console]::OutputEncoding
    [Console]::OutputEncoding = [Text.Encoding]::Unicode
    try { $names = @(wsl.exe -l -q) } finally { [Console]::OutputEncoding = $oldEnc }
    $distro = $names | ForEach-Object { ($_ -replace "[`0`r]", '').Trim() } | Where-Object { $_ -like 'Debian*' } | Select-Object -First 1
    if (-not $distro) {
        $ask = 'Debian for WSL is not installed. Install it now? Windows may need a restart, and Debian asks you to pick a user name the first time it starts.'
        if ([Windows.Forms.MessageBox]::Show($ask, 'Lethe Flasher', 'YesNo', 'Question') -eq 'Yes') {
            Start-Process wsl.exe -ArgumentList '--install', '-d', 'Debian' -Wait
        }
        throw 'Debian is not ready yet. Finish its first-time setup (restart if Windows asks), then run this again.'
    }
    $kernel = (wsl.exe -d $distro -u root --exec uname -r) -join ''
    if ($kernel -notmatch 'WSL2') { throw "$distro runs as WSL 1. It needs WSL 2. In PowerShell run:  wsl --set-version $distro 2" }
    $ver = (wsl.exe -d $distro -u root --exec cat /etc/debian_version) -join ''
    if ($ver -notmatch '^13|trixie') { throw "$distro is Debian $ver. The build needs Debian 13 (trixie)." }
    $free = (Get-PSDrive -Name ($env:SystemDrive.TrimEnd(':'))).Free
    if ($free -lt 25GB) { throw ('Only {0:N0} GB free on {1}. The build needs about 25 GB.' -f ($free / 1GB), $env:SystemDrive) }

    $outDir = Join-Path $Work 'build'
    New-Item -ItemType Directory -Force -Path $outDir | Out-Null
    Remove-Item (Join-Path $outDir 'lethe-amd64.iso*') -Force -ErrorAction SilentlyContinue
    $wslSrc = ((wsl.exe -d $distro -u root --exec wslpath -a $Root) -join '').Trim()
    $wslOut = ((wsl.exe -d $distro -u root --exec wslpath -a $outDir) -join '').Trim()

    # Linux-side build script, written with Unix line endings.
    $sh = @'
set -eu
src="$1"; out="$2"
rm -rf /root/lethe-src && mkdir -p /root/lethe-src
cd "$src"
tar --exclude=./build-vm --exclude=./.git --exclude=./usb-backup --exclude='./Lethe Flasher.app' --exclude='*.iso' --exclude='*.img' -cf - . | tar -xf - -C /root/lethe-src
cd /root/lethe-src
grep -rIlZ "$(printf '\r')" . 2>/dev/null | xargs -r -0 sed -i 's/\r$//'
ARCH=amd64 WORK=/var/tmp/lethe-amd64 DEBIAN_FRONTEND=noninteractive sh ./build.sh
iso=$(ls /var/tmp/lethe-amd64/*.iso | head -n 1)
cp "$iso" "$out/lethe-amd64.iso"
(cd "$out" && sha256sum lethe-amd64.iso > lethe-amd64.iso.sha256)
echo LETHE_BUILD_DONE
'@
    $shFile = Join-Path $env:TEMP 'lethe-wsl-build.sh'
    [IO.File]::WriteAllText($shFile, ($sh -replace "`r`n", "`n"), (New-Object Text.UTF8Encoding($false)))
    $wslSh = ((wsl.exe -d $distro -u root --exec wslpath -a $shFile) -join '').Trim()

    $log = Join-Path $env:TEMP 'lethe-build.log'
    $logErr = Join-Path $env:TEMP 'lethe-build-err.log'
    Remove-Item $log, $logErr -Force -ErrorAction SilentlyContinue
    $argLine = "-d $distro -u root --exec bash `"$wslSh`" `"$wslSrc`" `"$wslOut`""
    $p = Start-Process wsl.exe -ArgumentList $argLine -RedirectStandardOutput $log -RedirectStandardError $logErr -WindowStyle Hidden -PassThru
    $null = $p.Handle

    Begin-Phase 'Building' 0.01 0.80
    $watch = [Diagnostics.Stopwatch]::StartNew()
    $frac = 0.0
    $stage = 'Starting'
    while (-not $p.HasExited) {
        Start-Sleep -Milliseconds 400
        if ($script:cancel) {
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
            wsl.exe --terminate $distro | Out-Null
            throw 'Cancelled.'
        }
        $text = Read-Shared $log
        foreach ($m in $StageAt) {
            if ($text -match ("\] lb " + [regex]::Escape($m[0]) + "(\s|$)") -and $m[1] -ge $frac) {
                $frac = $m[1]
                if ($StageText.ContainsKey($m[0])) { $stage = $StageText[$m[0]] }
            }
        }
        $line = "Building: $stage"
        if ($frac -ge 0.6) { $line += ' - roughly {0} left' -f (Fmt ($watch.Elapsed.TotalSeconds * (1 - $frac) / $frac)) }
        else { $line += ' - typically 20 to 60 minutes in all' }
        $bar.Value = [int](1000 * (0.01 + 0.79 * $frac))
        $status.Text = $line
        $elapsed.Text = 'Time so far: ' + (Fmt $script:run.Elapsed.TotalSeconds)
        [Windows.Forms.Application]::DoEvents()
    }
    $text = Read-Shared $log
    $iso = Join-Path $outDir 'lethe-amd64.iso'
    if ($p.ExitCode -ne 0 -or $text -notmatch 'LETHE_BUILD_DONE' -or -not (Test-Path $iso)) {
        $tail = (($text -split "`n") | Select-Object -Last 6) -join "`r`n"
        $err = (Read-Shared $logErr).Trim()
        throw "The build failed.`r`n$err`r`n$tail"
    }
    return $iso
}

# ---------- 2. write and verify ----------
function Read-Full($stream, [byte[]]$buf, [int]$count) {
    $got = 0
    while ($got -lt $count) {
        $n = $stream.Read($buf, $got, $count - $got)
        if ($n -le 0) { break }
        $got += $n
    }
    return $got
}

# $a: bar position where checking starts, $b: where writing starts, $c: where verifying starts.
function Flash($stick, $iso, $a, $b, $c) {
    $isoSize = (Get-Item $iso).Length
    if ($stick.Size -lt $isoSize) { throw 'The stick is smaller than the image.' }

    $hashFile = "$iso.sha256"
    if (Test-Path $hashFile) {
        Begin-Phase 'Checking the image' $a $b
        $want = ((Get-Content $hashFile -TotalCount 1) -split '\s+')[0].ToLower()
        if ((Get-Sha $iso) -ne $want) { throw 'The image does not match its .sha256 file. It is damaged or was changed. Not writing.' }
    }

    # The list may be stale: make sure the same USB disk is still there and is not the system disk.
    $now = Get-Disk -Number $stick.Number
    if ($now.BusType -ne 'USB' -or $now.IsSystem -or $now.IsBoot -or $now.Size -ne $stick.Size) { throw 'That disk changed since the list was made. Press Look again.' }

    Begin-Phase 'Clearing the stick' $b $b
    Report 0 0
    try { Clear-Disk -Number $stick.Number -RemoveData -RemoveOEM -Confirm:$false } catch { }

    $sector = [math]::Max($stick.Sector, 512)
    $sha = [Security.Cryptography.SHA256]::Create()
    $buf = New-Object byte[] $Chunk
    $path = "\\.\PhysicalDrive$($stick.Number)"

    Begin-Phase 'Writing' $b $c
    $src = [IO.File]::OpenRead($iso)
    $dst = New-Object IO.FileStream($path, [IO.FileMode]::Open, [IO.FileAccess]::ReadWrite, [IO.FileShare]::ReadWrite, 1, [IO.FileOptions]::WriteThrough)
    try {
        $done = 0
        while ($done -lt $isoSize) {
            $n = Read-Full $src $buf $Chunk
            if ($n -le 0) { break }
            [void]$sha.TransformBlock($buf, 0, $n, $null, 0)
            $padded = [int]([math]::Ceiling($n / $sector) * $sector)
            if ($padded -gt $n) { [Array]::Clear($buf, $n, $padded - $n) }
            $dst.Write($buf, 0, $padded)
            $done += $n
            Report $done $isoSize
        }
        $dst.Flush()
    } finally { $dst.Dispose(); $src.Dispose() }
    [void]$sha.TransformFinalBlock((New-Object byte[] 0), 0, 0)
    $written = [BitConverter]::ToString($sha.Hash)

    Begin-Phase 'Checking what was written' $c 1.0
    $sha2 = [Security.Cryptography.SHA256]::Create()
    $rd = New-Object IO.FileStream($path, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite, 1)
    try {
        $left = $isoSize
        while ($left -gt 0) {
            $take = [int][math]::Min($left, $Chunk)
            $aligned = [int]([math]::Ceiling($take / $sector) * $sector)
            $n = Read-Full $rd $buf $aligned
            if ($n -lt $take) { throw 'The stick returned less than was written.' }
            [void]$sha2.TransformBlock($buf, 0, $take, $null, 0)
            $left -= $take
            Report ($isoSize - $left) $isoSize
        }
    } finally { $rd.Dispose() }
    [void]$sha2.TransformFinalBlock((New-Object byte[] 0), 0, 0)
    if ([BitConverter]::ToString($sha2.Hash) -ne $written) { throw 'What is on the stick does not match the image. Do not use this stick.' }
    try { Update-HostStorageCache } catch { }
}

# ---------- events ----------
$look.Add_Click({ Refresh-List; Update-Go })
$sure.Add_CheckedChanged({ Update-Go })
$list.Add_SelectedIndexChanged({ Update-Go })
$cancelBtn.Add_Click({ $script:cancel = $true; $status.Text = 'Cancelling...' })
$rbRelease.Add_CheckedChanged({ if ($rbRelease.Checked) { $script:fileIso = ''; $linkFile.Text = 'Use an image file I already have...'; Update-Go } })
$rbBuild.Add_CheckedChanged({ if ($rbBuild.Checked) { $script:fileIso = ''; $linkFile.Text = 'Use an image file I already have...'; Update-Go } })
$linkFile.Add_LinkClicked({
    $dlg = New-Object Windows.Forms.OpenFileDialog -Property @{ Filter = 'Disk image (*.iso)|*.iso'; Title = 'Choose the Lethe image' }
    if ($dlg.ShowDialog() -eq 'OK') {
        $script:fileIso = $dlg.FileName
        $rbRelease.Checked = $false; $rbBuild.Checked = $false
        $linkFile.Text = "Using: $($dlg.FileName)   (click to change)"
        Update-Go
    }
})

$go.Add_Click({
    $stick = $script:sticks[$list.SelectedIndex]
    $mode = 'file'
    if ($script:fileIso -eq '') { $mode = if ($rbBuild.Checked) { 'build' } else { 'release' } }
    $ask = "Erase this stick and put Lethe on it?`r`n`r`n$($stick.Text)`r`n`r`nEverything on it is lost and cannot be recovered."
    if ($mode -ne 'file') { $ask += "`r`n`r`nThe image is fetched first; the stick is erased only when it is ready." }
    if ([Windows.Forms.MessageBox]::Show($ask, 'Lethe Flasher', 'YesNo', 'Warning', 'Button2') -ne 'Yes') { return }

    foreach ($c in @($go, $list, $look, $sure, $rbRelease, $rbBuild, $linkFile)) { $c.Enabled = $false }
    $cancelBtn.Enabled = $true
    $script:cancel = $false
    $script:run = [Diagnostics.Stopwatch]::StartNew()
    try {
        switch ($mode) {
            'release' { $iso = Get-Release; Flash $stick $iso 0.50 0.53 0.80 }
            'build'   { $iso = Build-Here;  Flash $stick $iso 0.80 0.81 0.90 }
            default   { Flash $stick $script:fileIso 0.0 0.02 0.55 }
        }
        $bar.Value = 1000
        $total = Fmt $script:run.Elapsed.TotalSeconds
        $status.Text = "Done and verified in $total. You can unplug the stick."
        [void][Windows.Forms.MessageBox]::Show("Done and verified in $total. You can unplug the stick.", 'Lethe Flasher')
    } catch {
        $msg = $_.Exception.Message
        if ($msg -eq 'Cancelled.') { $status.Text = 'Cancelled. If writing had started, the stick is not usable until you flash it again.' }
        else {
            $status.Text = "Failed. Do not use this stick.`r`n$msg"
            [void][Windows.Forms.MessageBox]::Show("Failed. Do not use this stick unless it says it is fine.`r`n`r`n$msg", 'Lethe Flasher', 'OK', 'Error')
        }
    }
    $cancelBtn.Enabled = $false
    foreach ($c in @($list, $look, $sure, $rbRelease, $rbBuild, $linkFile)) { $c.Enabled = $true }
    $sure.Checked = $false
    Update-Go
})

Refresh-List
Update-Go
[void]$form.ShowDialog()
