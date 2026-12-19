[CmdletBinding()]
param(
    [switch]$ForceDependencies
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$runtimeDir = Join-Path $projectRoot ".runtime\python313"
$runtimePython = Join-Path $runtimeDir "python.exe"
$venvDir = Join-Path $projectRoot ".venv-launcher"
$venvPython = Join-Path $venvDir "Scripts\python.exe"
$requirements = Join-Path $projectRoot "requirements-lock-win10.txt"
$pythonVersion = "3.13.11"
$installerUrl = "https://www.python.org/ftp/python/$pythonVersion/python-$pythonVersion-amd64.exe"

function Test-Python313([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
    try {
        $code = "import struct,sys; print(str(sys.version_info[0])+'.'+str(sys.version_info[1])+'|'+str(struct.calcsize('P')*8))"
        $value = & $Path -c $code 2>$null
        return ($LASTEXITCODE -eq 0 -and $value -eq "3.13|64")
    } catch { return $false }
}

function Find-SystemPython313 {
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Python\Python313\python.exe"),
        (Join-Path $env:ProgramFiles "Python313\python.exe")
    )
    foreach ($name in @("python.exe", "python3.exe")) {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command -and $command.Source -notlike "*WindowsApps*") { $candidates += $command.Source }
    }
    foreach ($candidate in $candidates | Select-Object -Unique) {
        if (Test-Python313 $candidate) { return $candidate }
    }
    return $null
}

function Install-OfficialRuntime {
    New-Item -ItemType Directory -Path $runtimeDir -Force | Out-Null
    $installer = Join-Path ([IO.Path]::GetTempPath()) "ocrpdf-python-$pythonVersion-amd64.exe"
    Write-Host "Downloading the official Python $pythonVersion runtime..." -ForegroundColor Cyan
    Invoke-WebRequest -UseBasicParsing -Uri $installerUrl -OutFile $installer
    $signature = Get-AuthenticodeSignature -LiteralPath $installer
    if ($signature.Status -ne [System.Management.Automation.SignatureStatus]::Valid -or
        $signature.SignerCertificate.Subject -notmatch "Python Software Foundation") {
        throw "The downloaded Python installer did not have a valid Python Software Foundation signature."
    }
    $arguments = @(
        "/quiet", "InstallAllUsers=0", "TargetDir=$runtimeDir", "Include_pip=1",
        "Include_launcher=0", "Include_test=0", "AssociateFiles=0", "Shortcuts=0",
        "PrependPath=0", "CompileAll=0"
    )
    $process = Start-Process -FilePath $installer -ArgumentList $arguments -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw "Python installer failed with exit code $($process.ExitCode)." }
}

function Ensure-PortableBase {
    if (Test-Python313 $runtimePython) { return }
    $systemPython = Find-SystemPython313
    if ($systemPython) {
        $baseDir = & $systemPython -c "import sys; print(sys.base_prefix)"
        Write-Host "Copying Python $pythonVersion into the project-local runtime..." -ForegroundColor Cyan
        if (Test-Path -LiteralPath $runtimeDir) {
            $resolvedRuntime = [System.IO.Path]::GetFullPath($runtimeDir)
            if (-not $resolvedRuntime.StartsWith($projectRoot.TrimEnd("\") + "\", [System.StringComparison]::OrdinalIgnoreCase)) {
                throw "Refusing to replace a runtime outside the project."
            }
            Remove-Item -LiteralPath $resolvedRuntime -Recurse -Force
        }
        New-Item -ItemType Directory -Path $runtimeDir -Force | Out-Null
        Get-ChildItem -LiteralPath $baseDir -Force | ForEach-Object {
            Copy-Item -LiteralPath $_.FullName -Destination $runtimeDir -Recurse -Force
        }
    } else {
        Install-OfficialRuntime
    }
    if (-not (Test-Python313 $runtimePython)) { throw "The project-local Python runtime is missing or incompatible." }
}

function Repair-VenvConfig {
    if (-not (Test-Path -LiteralPath $venvDir)) { return }
    $configPath = Join-Path $venvDir "pyvenv.cfg"
    $content = @(
        "home = $runtimeDir",
        "include-system-site-packages = false",
        "version = $pythonVersion",
        "executable = $runtimePython",
        "command = $runtimePython -m venv $venvDir"
    ) -join "`n"
    [IO.File]::WriteAllText($configPath, $content + "`n", (New-Object Text.UTF8Encoding($false)))
}

function Test-RequiredImports {
    if (-not (Test-Path -LiteralPath $venvPython -PathType Leaf)) { return $false }
    Repair-VenvConfig
    $previousPreference = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $venvPython -c "import PySide6, qtawesome, paddle, paddleocr, cv2, pptx, PIL, fitz, requests" 2>$null
        $importExitCode = $LASTEXITCODE
    }
    finally { $ErrorActionPreference = $previousPreference }
    return $importExitCode -eq 0
}

$osVersion = [Environment]::OSVersion.Version
if ($osVersion.Major -lt 10) {
    throw "OCRPDF-TO-PPT uses Qt 6/PySide6 and supports Windows 10/11 x64 only. Windows 7 is not supported by this runtime."
}

Write-Host "OCRPDF-TO-PPT portable environment repair" -ForegroundColor Cyan
Write-Host "Project: $projectRoot"
Ensure-PortableBase

if (-not (Test-Path -LiteralPath $venvPython -PathType Leaf)) {
    if (Test-Path -LiteralPath $venvDir) { Remove-Item -LiteralPath $venvDir -Recurse -Force }
    Write-Host "Creating the relocatable application environment..."
    & $runtimePython -m venv $venvDir
    if ($LASTEXITCODE -ne 0) { throw "Failed to create the application environment." }
    Repair-VenvConfig
    $ForceDependencies = $true
}

Repair-VenvConfig
if ($ForceDependencies -or -not (Test-RequiredImports)) {
    Write-Host "Installing locked dependencies. The first repair can take several minutes..."
    & $venvPython -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw "Failed to upgrade pip." }
    & $venvPython -m pip uninstall -y opencv-python
    & $venvPython -m pip install -r $requirements
    if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }
    & $venvPython -m pip install --force-reinstall --no-deps "opencv-contrib-python==4.10.0.84"
    if ($LASTEXITCODE -ne 0) { throw "OpenCV repair failed." }
}

& $venvPython -m pip check
if ($LASTEXITCODE -ne 0) { throw "pip reported dependency conflicts." }
if (-not (Test-RequiredImports)) { throw "One or more required modules could not be imported." }
Write-Host "Repair completed. The Python base and all dependencies now travel with this folder." -ForegroundColor Green
