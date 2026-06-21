$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$EnvDir = Join-Path $Root '.matlab_verify_env'
$AnacondaPython = 'C:\program1\Anaconda3\python.exe'
$EnvPython = Join-Path $EnvDir 'Scripts\python.exe'
$Requirements = Join-Path $Root 'scripts\requirements-matlab-verify.txt'
$VerifyScript = Join-Path $Root 'scripts\matlab_control_verify.py'
$VcdPath = Join-Path $Root 'tb_ic_experiment.vcd'
$LogPath = Join-Path $Root 'matlab_control_verify.log'

if (-not (Test-Path -LiteralPath $EnvPython)) {
    Write-Host "Creating temporary MATLAB-style Python environment..."
    & $AnacondaPython -m venv $EnvDir
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

& $EnvPython -c "import control, numpy, scipy; from control.matlab import tf, c2d, lsim" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Installing MATLAB-style control dependencies..."
    & $EnvPython -m pip install --upgrade pip setuptools wheel
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $EnvPython -m pip install -r $Requirements
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

& $EnvPython $VerifyScript $VcdPath 2>&1 | Tee-Object -FilePath $LogPath
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
