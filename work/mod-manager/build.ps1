param([string]$Output)
$ErrorActionPreference = 'Stop'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
$workspace = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
if (!$Output) { $Output = Join-Path $workspace 'outputs/Gerenciador de Mods Castlevania.exe' }
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Output) | Out-Null
& $compiler /nologo /target:winexe /platform:x64 /optimize /r:System.Drawing.dll /r:System.Windows.Forms.dll /r:System.Web.Extensions.dll /codepage:65001 "/out:$output" (Join-Path $PSScriptRoot 'Manager.cs')
exit $LASTEXITCODE
