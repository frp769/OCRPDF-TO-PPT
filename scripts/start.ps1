[CmdletBinding()]
param(
    [switch]$PreflightOnly
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$runtimeDir = Join-Path $projectRoot ".runtime\python313"
$runtimePython = Join-Path $runtimeDir "python.exe"
$venvDir = Join-Path $projectRoot ".venv-launcher"
$python = Join-Path $venvDir "Scripts\python.exe"
$pythonw = Join-Path $venvDir "Scripts\pythonw.exe"
$launcher = Join-Path $projectRoot "launcher.pyw"
$preflightScript = Join-Path $PSScriptRoot "preflight.py"
$appIcon = Join-Path $projectRoot "assets\powerocr-icon.ico"
$runtimeVersion = $null

function Show-LaunchError([string]$message) {
    try {
        Add-Type -AssemblyName PresentationFramework
        [System.Windows.MessageBox]::Show(
            $message,
            "OCRPDF-TO-PPT",
            [System.Windows.MessageBoxButton]::OK,
            [System.Windows.MessageBoxImage]::Error
        ) | Out-Null
    }
    catch {
        Write-Host $message -ForegroundColor Red
    }
}

function Test-LocalRuntime {
    if (
        -not (Test-Path -LiteralPath $runtimePython -PathType Leaf) -or
        -not (Test-Path -LiteralPath $python -PathType Leaf) -or
        -not (Test-Path -LiteralPath $pythonw -PathType Leaf)
    ) {
        return $false
    }

    try {
        $probe = & $runtimePython -c "import struct, sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}|{struct.calcsize(chr(80)) * 8}')" 2>$null
        if ($LASTEXITCODE -ne 0 -or ([string]$probe).Trim() -notmatch '^(3\.13\.\d+)\|64$') {
            return $false
        }
        $script:runtimeVersion = $Matches[1]
        return $true
    }
    catch {
        return $false
    }
}

function Repair-VenvConfig {
    try {
        $config = @(
            "home = $runtimeDir"
            "include-system-site-packages = false"
            "version = $runtimeVersion"
            "executable = $runtimePython"
            "command = $runtimePython -m venv $venvDir"
        ) -join [System.Environment]::NewLine
        $venvConfig = Join-Path $venvDir "pyvenv.cfg"
        if ((Test-Path -LiteralPath $venvConfig) -and
            [System.IO.File]::ReadAllText($venvConfig).Trim() -eq $config.Trim()) {
            return $true
        }
        [System.IO.File]::WriteAllText(
            (Join-Path $venvDir "pyvenv.cfg"),
            $config + [System.Environment]::NewLine,
            (New-Object System.Text.UTF8Encoding($false))
        )
        return $true
    }
    catch {
        return $false
    }
}

function Invoke-Preflight {
    $startInfo = New-Object System.Diagnostics.ProcessStartInfo
    $startInfo.FileName = $python
    $startInfo.Arguments = ('"{0}"' -f $preflightScript)
    $startInfo.WorkingDirectory = $projectRoot
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    $startInfo.RedirectStandardOutput = $true
    $startInfo.RedirectStandardError = $true

    try {
        $checkProcess = New-Object System.Diagnostics.Process
        $checkProcess.StartInfo = $startInfo
        [void]$checkProcess.Start()
        $checkStdout = $checkProcess.StandardOutput.ReadToEnd()
        $checkStderr = $checkProcess.StandardError.ReadToEnd()
        $checkProcess.WaitForExit()
        return [pscustomobject]@{
            Success = ($checkProcess.ExitCode -eq 0)
            Output = ($checkStdout + "`n" + $checkStderr).Trim()
        }
    }
    catch {
        return [pscustomobject]@{
            Success = $false
            Output = $_.Exception.Message
        }
    }
}

if (
    -not (Test-Path -LiteralPath $launcher -PathType Leaf) -or
    -not (Test-Path -LiteralPath $preflightScript -PathType Leaf) -or
    -not (Test-LocalRuntime) -or
    -not (Repair-VenvConfig)
) {
    Show-LaunchError "The local OCRPDF-TO-PPT runtime is missing or damaged."
    exit 1
}

$env:VIRTUAL_ENV = $venvDir
$env:PYTHONNOUSERSITE = "1"
$env:Path = ((Join-Path $venvDir "Scripts") + ";" + $env:Path)

$check = Invoke-Preflight
if (-not $check.Success) {
    Show-LaunchError ("The local environment check failed:`n" + $check.Output)
    exit 1
}

if ($PreflightOnly) {
    Write-Host "Local environment preflight succeeded: $projectRoot" -ForegroundColor Green
    exit 0
}

# Keep the existing desktop shortcut icon in sync with the local application.
try {
    $desktopShortcut = Join-Path ([Environment]::GetFolderPath("Desktop")) "OCRPDF-TO-PPT.lnk"
    if ((Test-Path -LiteralPath $desktopShortcut) -and (Test-Path -LiteralPath $appIcon)) {
        $shell = New-Object -ComObject WScript.Shell
        $shortcut = $shell.CreateShortcut($desktopShortcut)
        $shortcut.IconLocation = ('{0},0' -f $appIcon)
        $shortcut.Save()
    }
}
catch {
    # Icon refresh is cosmetic and must never block application startup.
}

Start-Process -FilePath $pythonw `
    -ArgumentList ('"{0}"' -f $launcher) `
    -WorkingDirectory $projectRoot `
    -WindowStyle Hidden
