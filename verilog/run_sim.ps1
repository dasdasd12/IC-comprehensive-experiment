param(
    [int]$Cycles = 30000
)

$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$outDir = Join-Path $root 'icarus'
$tb = Join-Path $root 'tb/tb_ic_experiment.v'
$out = Join-Path $outDir 'tb_ic_experiment.vvp'
$vcd = Join-Path $root 'tb_ic_experiment.vcd'
$compileLog = Join-Path $root 'compile.log'
$simLog = Join-Path $root 'sim.log'

if (-not (Test-Path $outDir)) {
    New-Item -ItemType Directory -Path $outDir | Out-Null
}

Remove-Item -LiteralPath $vcd -ErrorAction SilentlyContinue

$srcFiles = Get-ChildItem -LiteralPath (Join-Path $root 'src') -Recurse -Include '*.v','*.sv' |
    Sort-Object FullName |
    Select-Object -ExpandProperty FullName

$iverilogArgs = @(
    '-g2012',
    '-s', 'tb_ic_experiment',
    '-P', "tb_ic_experiment.SIM_CYCLES=$Cycles",
    '-o', $out,
    $tb
) + $srcFiles

Write-Host "Compiling with iverilog..."
$compileOutput = & iverilog @iverilogArgs 2>&1
$compileExit = $LASTEXITCODE
if ($compileOutput) {
    $compileOutput | Tee-Object -FilePath $compileLog
} else {
    Set-Content -LiteralPath $compileLog -Value '' -Encoding UTF8
}
if ($compileExit -ne 0) {
    throw "iverilog failed with exit code $compileExit"
}

Write-Host "Running vvp..."
$simOutput = & vvp $out 2>&1
$simExit = $LASTEXITCODE
$simOutput | Tee-Object -FilePath $simLog
if ($simExit -ne 0) {
    throw "vvp failed with exit code $simExit"
}

if (-not (Test-Path $vcd)) {
    throw "VCD was not generated: $vcd"
}

$vvpInfo = Get-Item -LiteralPath $out
$vcdInfo = Get-Item -LiteralPath $vcd
Write-Host ("VVP: {0} ({1} bytes)" -f $vvpInfo.FullName, $vvpInfo.Length)
Write-Host ("VCD: {0} ({1} bytes)" -f $vcdInfo.FullName, $vcdInfo.Length)
