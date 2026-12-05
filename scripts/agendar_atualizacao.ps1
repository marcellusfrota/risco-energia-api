<#
.SYNOPSIS
    Agenda a rotina diária do produto (`risco update`, D-036) no Agendador de Tarefas do Windows.

.DESCRIPTION
    Roda uma vez por dia, com a conta do usuário atual. Se o computador estiver desligado ou
    dormindo no horário, roda assim que possível. Não exige rede: sem rede, a rotina registra
    a falha do catálogo e gera o site com os dados que já tem.

    O histórico fica em data/produto/execucoes.jsonl e os logs em data/produto/logs/.
    Ver a última execução: uv run risco update --status
    Remover a tarefa: Unregister-ScheduledTask -TaskName "Luzometro - atualizacao diaria" -Confirm:$false

.PARAMETER Hora
    Horário diário, no formato HH:mm. Padrão: 07:00.

.PARAMETER SemLogin
    Roda mesmo sem ninguém conectado (logon S4U, sem guardar senha). Exige o PowerShell como
    administrador. Sem esta opção, a tarefa roda só com o usuário conectado; nos dois casos,
    sem abrir janela (conhost --headless).
#>
param(
    [ValidatePattern('^\d{2}:\d{2}$')]
    [string]$Hora = "07:00",
    [switch]$SemLogin,
    [string]$NomeTarefa = "Luzometro - atualizacao diaria"
)

$ErrorActionPreference = "Stop"
$projeto = Split-Path -Parent $PSScriptRoot
$uv = Join-Path $env:LOCALAPPDATA "hermes\bin\uv.exe"
if (-not (Test-Path $uv)) {
    throw "uv não encontrado em $uv. Ajuste o caminho neste script."
}

# conhost --headless roda o programa de console sem abrir janela na tela do usuário.
$acao = New-ScheduledTaskAction -Execute "conhost.exe" `
    -Argument "--headless `"$uv`" run --no-sync risco update" -WorkingDirectory $projeto
$gatilho = New-ScheduledTaskTrigger -Daily -At $Hora
$config = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Hours 2) -MultipleInstances IgnoreNew
$logon = if ($SemLogin) { "S4U" } else { "Interactive" }
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType $logon -RunLevel Limited

Register-ScheduledTask -TaskName $NomeTarefa -Action $acao -Trigger $gatilho -Settings $config `
    -Principal $principal -Force `
    -Description "Luzômetro: confere o catálogo da ANEEL, incorpora versões novas e gera o site (risco update, D-036)." |
    Out-Null

Get-ScheduledTask -TaskName $NomeTarefa | Get-ScheduledTaskInfo |
    Select-Object TaskName, NextRunTime, LastRunTime, LastTaskResult
