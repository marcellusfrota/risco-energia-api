<#
.SYNOPSIS
    Rotina diária com envio à AWS (D-040): `risco update` e, em seguida, o envio da publicação.

.DESCRIPTION
    Roda na pasta api/. Envia o arquivo de publicação (`luzometro-admin publication push`) quando
    a rotina termina com 0 (tudo certo) ou 2 (alguma fonte falhou e o site saiu com os dados
    anteriores): nos dois casos o arquivo local é o último válido. Com 1 (outra rotina rodando)
    ou 3 (site não gerado), nada é enviado.

    O envio usa o perfil da AWS indicado e o bucket de LUZOMETRO_DATA_BUCKET (no .env de api/).

    Código de saída: o da rotina; ou 4, se a rotina terminou com 0 ou 2 e o envio falhou.
    Para agendar: .\scripts\agendar_atualizacao.ps1 -ComEnvio

.PARAMETER Perfil
    Perfil da AWS CLI usado no envio. Padrão: luzometro-publicador.
#>
param(
    [string]$Perfil = "luzometro-publicador"
)

$ErrorActionPreference = "Stop"
$projeto = Split-Path -Parent $PSScriptRoot
$uv = Join-Path $env:LOCALAPPDATA "hermes\bin\uv.exe"
if (-not (Test-Path $uv)) {
    throw "uv não encontrado em $uv. Ajuste o caminho neste script."
}
Set-Location $projeto

& $uv run --no-sync risco update
$rotina = $LASTEXITCODE
if ($rotina -ne 0 -and $rotina -ne 2) {
    Write-Output "A rotina terminou com o código ${rotina}; nada foi enviado."
    exit $rotina
}

$env:AWS_PROFILE = $Perfil
& $uv run --no-sync --package luzometro-api luzometro-admin publication push
if ($LASTEXITCODE -ne 0) {
    Write-Output "O envio falhou (código ${LASTEXITCODE}); o site segue com a publicação anterior."
    exit 4
}
exit $rotina
