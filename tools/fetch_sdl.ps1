# Downloads the pinned SDL3 release into vendor\ (SDL3.dll and its licence) and checks its
# SHA-256. Used by CI and build.bat; GameNow bundles the DLL for PlayStation/Switch pads.
$ErrorActionPreference = 'Stop'
$version = '3.4.20'
$sha256 = '368bed8b24e44ad9ea372990814f2343fcfb9e468abb7f8f4a3bc146c7304752'
$url = "https://github.com/libsdl-org/SDL/releases/download/release-$version/SDL3-$version-win32-x64.zip"
$root = Split-Path -Parent $PSScriptRoot
$vendor = Join-Path $root 'vendor'
New-Item -ItemType Directory -Force -Path $vendor | Out-Null
$zip = Join-Path $env:TEMP "SDL3-$version-win32-x64.zip"
Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing
$actual = (Get-FileHash -Algorithm SHA256 $zip).Hash.ToLower()
if ($actual -ne $sha256) { throw "SDL3 download checksum mismatch: $actual" }
$out = Join-Path $env:TEMP "SDL3-$version"
if (Test-Path $out) { Remove-Item -Recurse -Force $out }
Expand-Archive -Path $zip -DestinationPath $out
Copy-Item (Join-Path $out 'SDL3.dll') $vendor -Force
Copy-Item (Join-Path $out 'LICENSE.txt') (Join-Path $vendor 'SDL3-LICENSE.txt') -Force
Write-Host "SDL3 $version ready in $vendor"
