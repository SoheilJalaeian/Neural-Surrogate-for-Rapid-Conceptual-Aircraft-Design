# Run from the project root with Python 3.14 and 3.13 installed.
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
function Invoke-ProjectPython {
    param([string]$Executable, [string[]]$Arguments)
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) {throw "$Executable failed with status $LASTEXITCODE"}
}
Invoke-ProjectPython py @("-3.14","-m","venv","--without-pip",".clean")
Invoke-ProjectPython py @("-3.13","-m","venv","--without-pip",".vspenv")
Invoke-ProjectPython py @("-3.14","-m","pip","--python",".clean\Scripts\python.exe","install","-r","requirements.lock")
Invoke-ProjectPython py @("-3.14","-m","pip","--python",".vspenv\Scripts\python.exe","install","numpy==2.4.6")
New-Item -ItemType Directory -Force tools | Out-Null
function Get-PinnedPackage {
    param([string]$Url,[string]$Path,[string]$Digest)
    if (-not (Test-Path -LiteralPath $Path)) {
        Invoke-WebRequest -Uri $Url -OutFile $Path -UseBasicParsing
    }
    if ((Get-FileHash -LiteralPath $Path).Hash -ne $Digest) {
        throw "Package mismatch for $Path. Check the vendor release and repeat validation before changing the pin."
    }
}
Get-PinnedPackage "https://web.mit.edu/drela/Public/web/avl/avl352.exe" "tools\avl352.exe" "443520D255408491222A8DF9060BD000F78DA95A68845A2F6EFDBC67E203F07A"
Get-PinnedPackage "https://openvsp.org/download.php?file=zips%2Fcurrent%2Fwindows%2FOpenVSP-3.57.1-win64-Python3.13.zip" "tools\vsp.zip" "0DECCFE9403DD0A003B73649C3D46D0036DC63E588F7B648A314E5DB06BA652A"
Get-PinnedPackage "https://web.mit.edu/drela/Public/web/xfoil/XFOIL6.99.zip" "tools\xfoil.zip" "E13E8FE5CC38D8AC2626E9D3B17643BDCFAA63791619F042AFDAA7CD103BCB08"
if (-not (Test-Path "tools\xfoil.exe")) {
    tar.exe -xf "tools\xfoil.zip" -C tools xfoil.exe
    if ($LASTEXITCODE -ne 0) { throw "XFOIL extraction failed" }
}
if (-not (Test-Path "tools\OpenVSP-3.57.1-win64")) {
    Expand-Archive -LiteralPath "tools\vsp.zip" -DestinationPath "tools"
}
foreach ($folder in ("data","reports","study","models")) {
    New-Item -ItemType Directory -Force $folder | Out-Null
}
Invoke-ProjectPython ".vspenv\Scripts\python.exe" @("-c","from src.openvsp import v; print(v.GetVSPVersion())")
