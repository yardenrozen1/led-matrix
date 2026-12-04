# Sets up the LED matrix "brain" on this computer (meant for the old laptop that runs it 24/7).
# Run it from the project folder, in PowerShell:
#   powershell -ExecutionPolicy Bypass -File setup.ps1
# It asks before every change to Windows settings. Safe to run again.
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$brain = Join-Path $root 'brain'
$venvPython = Join-Path $brain '.venv\Scripts\python.exe'
$taskName = 'LED matrix brain'

function Step($n, $text) { Write-Host "`n[$n/6] $text" -ForegroundColor Cyan }
function Ask($question) { (Read-Host "$question (y/n)") -match '^[yY]' }
function Ok($text) { Write-Host "  OK: $text" -ForegroundColor Green }
function Warn($text) { Write-Host "  ! $text" -ForegroundColor Yellow }

# Python 3.10 or newer: the libraries need it
function Find-Python {
    foreach ($candidate in @(@('py', '-3.15'), @('py', '-3.13'), @('py', '-3'), @('python'))) {
        try {
            $exe, $pyArgs = $candidate
            $ok = & $exe @pyArgs -c 'import sys; print(sys.version_info >= (3, 10))' 2>$null
            if ($ok -eq 'True') { return , $candidate }
        } catch {}
    }
    return $null
}

Step 1 'Python'
$python = Find-Python
if (-not $python) {
    if ((Get-Command winget -ErrorAction SilentlyContinue) -and (Ask 'Python is missing. Install Python 3.13 with winget?')) {
        winget install -e --id Python.Python.3.13 --accept-package-agreements --accept-source-agreements
        $python = Find-Python
    }
    if (-not $python) {
        Warn 'Install Python from https://www.python.org/downloads/ (tick "Add python.exe to PATH"), then run setup.ps1 again.'
        exit 1
    }
}
$pyExe, $pyArgs = $python
Ok ("Python: " + (& $pyExe @pyArgs --version))

Step 2 'Brain libraries'
if (Test-Path $venvPython) {
    try { & $venvPython -c 'import sys' 2>$null; if ($LASTEXITCODE -ne 0) { throw 'broken' } }
    catch {
        # a .venv copied from another computer points at that computer's Python: rebuild it
        Warn 'The .venv folder does not work on this computer (copied from another one?): rebuilding it.'
        Remove-Item -Recurse -Force (Join-Path $brain '.venv')
    }
}
if (-not (Test-Path $venvPython)) { & $pyExe @pyArgs -m venv (Join-Path $brain '.venv') }
& $venvPython -m pip install --disable-pip-version-check -q -r (Join-Path $brain 'requirements.txt')
if ($LASTEXITCODE -ne 0) { Warn 'Installing the libraries failed (internet?). Run setup.ps1 again.'; exit 1 }
Push-Location $brain
$env:PYTHONIOENCODING = 'utf-8'
& $venvPython check_all.py
$checks = $LASTEXITCODE
Pop-Location
if ($checks -ne 0) { Warn 'A self-check failed: see above.'; exit 1 }
Ok 'libraries installed, self-checks pass'

Step 3 'Microphone test'
Read-Host 'Play a song near this computer now, then press Enter (it listens 12 seconds)'
Push-Location $brain
& $venvPython recognize.py
Pop-Location
if (-not (Ask 'Was the song recognized?')) {
    Warn 'Move the computer closer to the music or turn it up, or use a USB microphone. You can run setup.ps1 again later.'
}

Step 4 'Start the brain by itself when this computer starts'
if (Ask "Create the Windows task '$taskName' (starts at sign-in, restarts if it stops)?") {
    $command = "Set-Location '$brain'; `$env:PYTHONIOENCODING='utf-8'; & '$venvPython' brain.py ledmatrix.local *> brain.log"
    $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -WindowStyle Hidden -Command `"$command`""
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1)
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
    Ok "task created; the brain's log is in brain\brain.log"
    Warn 'It starts after you sign in: turn on automatic sign-in, or stay signed in, so a restart brings it back.'
}

Step 5 'Never sleep while plugged in'
if (Ask 'Plugged in: never sleep, and do nothing when the lid closes?') {
    powercfg /change standby-timeout-ac 0
    powercfg /change hibernate-timeout-ac 0
    powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
    powercfg /setactive SCHEME_CURRENT
    Ok 'power settings changed (on battery nothing changed)'
}

Step 6 'Opening the site from a phone'
$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if ($admin -and (Ask 'Allow phones on the home network to open the site (port 8080, private networks only)?')) {
    New-NetFirewallRule -DisplayName 'LED matrix site' -Direction Inbound -Protocol TCP -LocalPort 8080 -Action Allow -Profile Private | Out-Null
    Ok 'firewall rule added'
} elseif (-not $admin) {
    Warn 'Not run as administrator: when Windows asks about Python and networks, allow PRIVATE networks.'
}
Warn 'The home WiFi must be set as a Private network in Windows, and the board must be on the same WiFi.'

$ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.PrefixOrigin -in 'Dhcp', 'Manual' -and $_.IPAddress -notlike '169.*' } | Select-Object -First 1).IPAddress
Write-Host "`nDone. The site will be at http://${ip}:8080" -ForegroundColor Green
Warn 'Only one brain may run: stop the brain on any other computer.'
if ((Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) -and (Ask 'Start the brain now?')) {
    Start-ScheduledTask -TaskName $taskName
    Ok 'started'
}
