param(
    [string]$Dxc = '',
    [string]$BuildDirectory = 'build',
    [switch]$SkipTest
)
$ErrorActionPreference = 'Stop'
if (!$Dxc) {
    $cmd = Get-Command dxc.exe -ErrorAction SilentlyContinue
    if ($cmd) { $Dxc = $cmd.Source }
}
if (!$Dxc) {
    $sdk = Join-Path ([Environment]::GetEnvironmentVariable('ProgramFiles(x86)')) 'Windows Kits\10\bin'
    if (Test-Path -LiteralPath $sdk) {
        foreach ($version in (Get-ChildItem -LiteralPath $sdk -Directory | Where-Object Name -Match '^\d+\.\d+\.\d+\.\d+$' | Sort-Object { [Version]$_.Name } -Descending)) {
            $candidate = Join-Path $version.FullName 'x64\dxc.exe'
            if (Test-Path -LiteralPath $candidate -PathType Leaf) { $Dxc = $candidate; break }
        }
    }
}
if (!$Dxc -or !(Test-Path -LiteralPath $Dxc -PathType Leaf)) {
    throw 'Set -Dxc to the full path of a Microsoft dxc.exe (Windows SDK or official DirectXShaderCompiler release).'
}
$build = [IO.Path]::GetFullPath($BuildDirectory)
& cmake -S $PSScriptRoot -B $build -A x64 -G 'Visual Studio 17 2022' "-DDXC_EXECUTABLE=$Dxc"
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& cmake --build $build --config Release
if ($LASTEXITCODE) { exit $LASTEXITCODE }
if (!$SkipTest) {
    & ctest --test-dir $build -C Release --output-on-failure
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
