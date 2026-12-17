# Lethe Flasher for Windows: pick a USB stick, confirm, write the image, verify it.
# Run it with "Flash Lethe.bat". It asks for administrator rights because raw disk
# writes need them. Only USB disks that are not the system disk are offered.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms, System.Drawing

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) {
    Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`""
    exit
}

$Chunk = 4MB

function Find-Iso {
    foreach ($dir in @($PSScriptRoot, (Split-Path $PSScriptRoot), (Split-Path (Split-Path $PSScriptRoot)))) {
        $p = Join-Path $dir 'lethe-amd64.iso'
        if (Test-Path $p) { return $p }
    }
    return ''
}

function Get-Sticks {
    $out = @()
    foreach ($d in Get-Disk) {
        if ($d.BusType -ne 'USB' -or $d.IsSystem -or $d.IsBoot) { continue }
        $gb = [math]::Round($d.Size / 1GB, 1)
        $out += [pscustomobject]@{ Number = $d.Number; Size = $d.Size; Sector = [int]$d.LogicalSectorSize; Text = "Disk $($d.Number)   $($d.FriendlyName), $gb GB" }
    }
    return $out
}

$form = New-Object Windows.Forms.Form
$form.Text = 'Lethe Flasher'
$form.Size = New-Object Drawing.Size(560, 380)
$form.StartPosition = 'CenterScreen'
$form.FormBorderStyle = 'FixedDialog'
$form.MaximizeBox = $false

function Add-Control($ctl, $x, $y, $w, $h) {
    $ctl.Location = New-Object Drawing.Point($x, $y)
    $ctl.Size = New-Object Drawing.Size($w, $h)
    $form.Controls.Add($ctl)
    return $ctl
}

$null = Add-Control (New-Object Windows.Forms.Label -Property @{ Text = 'Which stick? It will be erased.' }) 20 18 500 20
$list = Add-Control (New-Object Windows.Forms.ComboBox -Property @{ DropDownStyle = 'DropDownList' }) 20 42 420 24
$look = Add-Control (New-Object Windows.Forms.Button -Property @{ Text = 'Look again' }) 450 40 80 26

$null = Add-Control (New-Object Windows.Forms.Label -Property @{ Text = 'Image' }) 20 84 500 20
$isoBox = Add-Control (New-Object Windows.Forms.TextBox -Property @{ ReadOnly = $true; Text = (Find-Iso) }) 20 108 420 24
$browse = Add-Control (New-Object Windows.Forms.Button -Property @{ Text = 'Browse...' }) 450 106 80 26

$sure = Add-Control (New-Object Windows.Forms.CheckBox -Property @{ Text = 'I understand everything on this stick will be lost for good.' }) 20 152 510 24
$go = Add-Control (New-Object Windows.Forms.Button -Property @{ Text = 'Erase and flash'; Enabled = $false }) 20 186 510 36
$bar = Add-Control (New-Object Windows.Forms.ProgressBar -Property @{ Minimum = 0; Maximum = 200 }) 20 240 510 22
$status = Add-Control (New-Object Windows.Forms.Label -Property @{ Text = 'Ready.' }) 20 270 510 60

$script:sticks = @()
function Refresh-List {
    $script:sticks = @(Get-Sticks)
    $list.Items.Clear()
    foreach ($s in $script:sticks) { [void]$list.Items.Add($s.Text) }
    if ($script:sticks.Count -gt 0) { $list.SelectedIndex = 0; $status.Text = 'Ready.' }
    else { $status.Text = 'No USB stick found. Plug it in, then press Look again.' }
}
function Update-Go { $go.Enabled = ($sure.Checked -and $list.SelectedIndex -ge 0 -and (Test-Path $isoBox.Text)) }

function Read-Full($stream, [byte[]]$buf, [int]$count) {
    $got = 0
    while ($got -lt $count) {
        $n = $stream.Read($buf, $got, $count - $got)
        if ($n -le 0) { break }
        $got += $n
    }
    return $got
}

function Step($text, $value) {
    $status.Text = $text
    $bar.Value = [math]::Min([int]$value, 200)
    [Windows.Forms.Application]::DoEvents()
}

function Flash($stick, $iso) {
    $isoSize = (Get-Item $iso).Length
    # The list may be stale: make sure the same USB disk is still there and is not the system disk.
    $now = Get-Disk -Number $stick.Number
    if ($now.BusType -ne 'USB' -or $now.IsSystem -or $now.IsBoot -or $now.Size -ne $stick.Size) { throw 'That disk changed since the list was made. Press Look again.' }
    if ($stick.Size -lt $isoSize) { throw 'The stick is smaller than the image.' }

    Step 'Checking the image...' 0
    $hashFile = "$iso.sha256"
    if (Test-Path $hashFile) {
        $want = ((Get-Content $hashFile -TotalCount 1) -split '\s+')[0].ToLower()
        $have = (Get-FileHash $iso -Algorithm SHA256).Hash.ToLower()
        if ($want -ne $have) { throw 'The image does not match its .sha256 file. It is damaged or was changed. Not writing.' }
    }

    Step 'Clearing the stick...' 0
    try { Clear-Disk -Number $stick.Number -RemoveData -RemoveOEM -Confirm:$false } catch { }

    $sector = [math]::Max($stick.Sector, 512)
    $sha = [Security.Cryptography.SHA256]::Create()
    $buf = New-Object byte[] $Chunk
    $path = "\\.\PhysicalDrive$($stick.Number)"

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
            Step ("Writing: {0}%" -f [int](100 * $done / $isoSize)) (100 * $done / $isoSize)
        }
        $dst.Flush()
    } finally { $dst.Dispose(); $src.Dispose() }
    [void]$sha.TransformFinalBlock((New-Object byte[] 0), 0, 0)
    $written = [BitConverter]::ToString($sha.Hash)

    $sha2 = [Security.Cryptography.SHA256]::Create()
    $rd = New-Object IO.FileStream($path, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite, 1)
    try {
        $left = $isoSize
        while ($left -gt 0) {
            $want = [int][math]::Min($left, $Chunk)
            $aligned = [int]([math]::Ceiling($want / $sector) * $sector)
            $n = Read-Full $rd $buf $aligned
            if ($n -lt $want) { throw 'The stick returned less than was written.' }
            [void]$sha2.TransformBlock($buf, 0, $want, $null, 0)
            $left -= $want
            Step ("Checking what was written: {0}%" -f [int](100 * ($isoSize - $left) / $isoSize)) (100 + 100 * ($isoSize - $left) / $isoSize)
        }
    } finally { $rd.Dispose() }
    [void]$sha2.TransformFinalBlock((New-Object byte[] 0), 0, 0)
    if ([BitConverter]::ToString($sha2.Hash) -ne $written) { throw 'What is on the stick does not match the image. Do not use this stick.' }
    try { Update-HostStorageCache } catch { }
}

$look.Add_Click({ Refresh-List; Update-Go })
$sure.Add_CheckedChanged({ Update-Go })
$list.Add_SelectedIndexChanged({ Update-Go })
$browse.Add_Click({
    $dlg = New-Object Windows.Forms.OpenFileDialog -Property @{ Filter = 'Disk image (*.iso)|*.iso'; Title = 'Choose the Lethe image' }
    if ($dlg.ShowDialog() -eq 'OK') { $isoBox.Text = $dlg.FileName; Update-Go }
})
$go.Add_Click({
    $stick = $script:sticks[$list.SelectedIndex]
    $ask = "Erase this stick and put Lethe on it?`r`n`r`n$($stick.Text)`r`n`r`nEverything on it is lost and cannot be recovered."
    if ([Windows.Forms.MessageBox]::Show($ask, 'Lethe Flasher', 'YesNo', 'Warning', 'Button2') -ne 'Yes') { return }
    foreach ($c in @($go, $list, $look, $browse, $sure)) { $c.Enabled = $false }
    try {
        Flash $stick $isoBox.Text
        $bar.Value = 200
        $status.Text = 'Done and verified. You can unplug the stick.'
        [void][Windows.Forms.MessageBox]::Show('Done and verified. You can unplug the stick.', 'Lethe Flasher')
    } catch {
        $status.Text = "Flashing failed. Do not use this stick.`r`n$($_.Exception.Message)"
        [void][Windows.Forms.MessageBox]::Show("Flashing failed. Do not use this stick.`r`n`r`n$($_.Exception.Message)", 'Lethe Flasher', 'OK', 'Error')
    }
    foreach ($c in @($list, $look, $browse, $sure)) { $c.Enabled = $true }
    $sure.Checked = $false
    Update-Go
})

Refresh-List
Update-Go
[void]$form.ShowDialog()
