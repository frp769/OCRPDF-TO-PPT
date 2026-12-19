$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$runtimeDir = Join-Path $projectRoot ".runtime\python313"
$runtimePython = Join-Path $runtimeDir "python.exe"
$python = Join-Path $projectRoot ".venv-launcher\Scripts\python.exe"
$pythonw = Join-Path $projectRoot ".venv-launcher\Scripts\pythonw.exe"
$launcher = Join-Path $projectRoot "launcher.pyw"
$preflightScript = Join-Path $PSScriptRoot "preflight.py"
$appIcon = Join-Path $projectRoot "assets\powerocr-icon.ico"

# Keep the existing desktop launcher in sync with the application's icon.
# This is best-effort so a missing/locked shortcut never blocks startup.
try {
    $desktopShortcut = Join-Path ([Environment]::GetFolderPath("Desktop")) "OCRPDF-TO-PPT.lnk"
    if ((Test-Path -LiteralPath $desktopShortcut) -and (Test-Path -LiteralPath $appIcon)) {
        $shell = New-Object -ComObject WScript.Shell
        $shortcut = $shell.CreateShortcut($desktopShortcut)
        # WScript expects an unquoted `path,index` value.  Quoting the path
        # makes Explorer treat the location as invalid and show a blank icon.
        $shortcut.IconLocation = ('{0},0' -f $appIcon)
        $shortcut.Save()
    }
}
catch {
    # Shortcut customization is cosmetic; continue to launch the application.
}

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
        Write-Host $message
    }
}

function Invoke-EnvironmentRepair {
    & powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "setup.ps1")
    return $LASTEXITCODE -eq 0
}

function Repair-VenvConfig {
    if (-not (Test-Path -LiteralPath $runtimePython -PathType Leaf) -or -not (Test-Path -LiteralPath (Split-Path -Parent $python))) { return $false }
    $version = & $runtimePython -c "import sys; print('.'.join(map(str, sys.version_info[:3])))" 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $version.StartsWith("3.13.")) { return $false }
    $configPath = Join-Path (Split-Path -Parent (Split-Path -Parent $python)) "pyvenv.cfg"
    $content = @(
        "home = $runtimeDir",
        "include-system-site-packages = false",
        "version = $version",
        "executable = $runtimePython",
        "command = $runtimePython -m venv " + (Split-Path -Parent (Split-Path -Parent $python))
    ) -join "`n"
    [IO.File]::WriteAllText($configPath, $content + "`n", (New-Object Text.UTF8Encoding($false)))
    return $true
}

if (-not (Repair-VenvConfig) -or -not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath $pythonw)) {
    Write-Host "Portable Python environment is missing; starting automatic repair..."
    if (-not (Invoke-EnvironmentRepair)) {
        Show-LaunchError "The portable environment could not be repaired. Run 安装或修复依赖.bat and read the concrete error."
        exit 1
    }
}

if (-not (Test-Path -LiteralPath $launcher) -or -not (Test-Path -LiteralPath $preflightScript)) {
    Show-LaunchError "One or more launcher files are missing. Please restore the project files."
    exit 1
}

$startInfo = New-Object System.Diagnostics.ProcessStartInfo
$startInfo.FileName = $python
$startInfo.Arguments = ('"{0}"' -f $preflightScript)
$startInfo.WorkingDirectory = $projectRoot
$startInfo.UseShellExecute = $false
$startInfo.CreateNoWindow = $true
$startInfo.RedirectStandardOutput = $true
$startInfo.RedirectStandardError = $true

$checkProcess = New-Object System.Diagnostics.Process
$checkProcess.StartInfo = $startInfo
[void]$checkProcess.Start()
$checkStdout = $checkProcess.StandardOutput.ReadToEnd()
$checkStderr = $checkProcess.StandardError.ReadToEnd()
$checkProcess.WaitForExit()

if ($checkProcess.ExitCode -ne 0) {
    $checkOutput = ($checkStdout + "`n" + $checkStderr).Trim()
    Write-Host "Environment check failed; trying one automatic dependency repair..."
    if (-not (Invoke-EnvironmentRepair)) {
        Show-LaunchError ("Environment check failed:`n" + $checkOutput + "`n`nAutomatic repair also failed. Run 安装或修复依赖.bat.")
        exit 1
    }
    $checkProcess = New-Object System.Diagnostics.Process
    $checkProcess.StartInfo = $startInfo
    [void]$checkProcess.Start()
    $checkStdout = $checkProcess.StandardOutput.ReadToEnd()
    $checkStderr = $checkProcess.StandardError.ReadToEnd()
    $checkProcess.WaitForExit()
    if ($checkProcess.ExitCode -ne 0) {
        Show-LaunchError (("Environment check still fails after repair:`n" + $checkStdout + "`n" + $checkStderr).Trim())
        exit 1
    }
}

Start-Process -FilePath $pythonw `
    -ArgumentList ('"{0}"' -f $launcher) `
    -WorkingDirectory $projectRoot `
    -WindowStyle Hidden
