$ErrorActionPreference = 'Stop'
if (!$env:COD_BUILD_115) { throw 'Defina COD_BUILD_115 com a pasta do port compilado.' }
$python = if ($env:COD_PYTHON) { $env:COD_PYTHON } else { 'py' }
Push-Location $PSScriptRoot
try {
    & $python -B -c "import tkinter, numpy, scipy, PIL"
    if ($LASTEXITCODE) { throw 'Confira o Python e requirements.txt.' }
    & ./work/mod-manager/build.ps1
    if ($LASTEXITCODE) { throw 'Gerenciador' }
    & ./outputs/Gallery/build.ps1
    if ($LASTEXITCODE) { throw 'Gallery' }
    & ./work/cdapi/build.ps1 -Extensions
    if ($LASTEXITCODE) { throw 'CDAPI' }
    & ./work/cdapi/build.ps1 -Extensions -WithCdmf
    if ($LASTEXITCODE) { throw 'CDMF' }
    foreach ($flag in '--gallery','--enemies','--events') {
        & $python -B -X utf8 ./outputs/CDMF/Fase3/build.py $flag
        if ($LASTEXITCODE) { throw "Falha em $flag" }
    }
    & $python -B -X utf8 ./verificar.py
    if ($LASTEXITCODE) { throw 'Verificacao final' }
} finally { Pop-Location }
