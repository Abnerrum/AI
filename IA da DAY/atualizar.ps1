param([string]$Pacote, [switch]$SemPreparar)
# Atualiza o programa a partir de um ZIP (ou pasta) da versao nova SEM perder o que foi aprendido.
# 1) Faz copia de seguranca completa da pasta atual (menos o venv) em ..\backups_assistente\
# 2) Copia so os arquivos do programa. Memorias, conversas, anexos, skills, banco e configuracoes
#    locais NUNCA sao sobrescritos; se a versao nova trouxer outra versao deles, ela fica guardada
#    em painel_dados\atualizacao_pendente\<data>\ para o agente juntar depois.
# 3) Nenhum arquivo local e apagado.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$raiz = (Get-Location).Path

# Itens que pertencem a este computador e ao que o agente aprendeu.
$pastasProtegidas = @('painel_dados', 'anexos', 'relatorios', 'sessoes', '.claude')
$arquivosProtegidos = @('APRENDIZADO.md', 'CLAUDE.md', 'controle_frota_cobli.md', '.env')
$ignorar = @('venv', '__pycache__', '.pytest_cache', '.git')

function Protegido([string]$relativo) {
    $partes = $relativo -split '[\\/]'
    if ($partes[0] -in $pastasProtegidas) { return $true }
    if ($relativo -in $arquivosProtegidos) { return $true }
    if ($partes[-1] -like 'assistente.db*') { return $true }
    if ($partes[-1] -like '*.encolhida.md') { return $true }
    return $false
}

try {
    if (-not $Pacote) {
        Add-Type -AssemblyName System.Windows.Forms
        $janela = New-Object System.Windows.Forms.OpenFileDialog
        $janela.Title = 'Escolha o ZIP da versao nova do Assistente'
        $janela.Filter = 'Pacote do assistente (*.zip)|*.zip'
        $janela.InitialDirectory = [Environment]::GetFolderPath('UserProfile') + '\Downloads'
        if ($janela.ShowDialog() -ne 'OK') { Write-Host 'Nenhum arquivo escolhido. Nada foi alterado.'; exit 0 }
        $Pacote = $janela.FileName
    }
    if (-not (Test-Path $Pacote)) { throw "Nao encontrei: $Pacote" }

    $carimbo = Get-Date -Format 'yyyy-MM-dd_HHmmss'

    Write-Host '[1/4] Copia de seguranca de tudo (menos o venv)...'
    $pastaBackups = Join-Path (Split-Path $raiz -Parent) 'backups_assistente'
    New-Item -ItemType Directory -Force $pastaBackups | Out-Null
    $zipBackup = Join-Path $pastaBackups "antes_atualizar_$carimbo.zip"
    $itens = Get-ChildItem -Force | Where-Object { $_.Name -notin $ignorar -and $_.Name -notlike 'venv*' }
    Compress-Archive -Path $itens.FullName -DestinationPath $zipBackup -Force
    Write-Host "      Backup: $zipBackup"

    Write-Host '[2/4] Abrindo a versao nova...'
    $temporaria = Join-Path $env:TEMP "assistente_novo_$carimbo"
    if ((Get-Item $Pacote).PSIsContainer) {
        $origem = (Resolve-Path $Pacote).Path
    } else {
        Expand-Archive -Path $Pacote -DestinationPath $temporaria -Force
        $origem = $temporaria
        # ZIP com uma pasta dentro (ex.: assistente-web\...): entra nela.
        $conteudo = @(Get-ChildItem $origem -Force)
        if ($conteudo.Count -eq 1 -and $conteudo[0].PSIsContainer) { $origem = $conteudo[0].FullName }
    }
    if (-not (Test-Path (Join-Path $origem 'painel.py'))) {
        throw 'O ZIP nao parece ser do Assistente (falta painel.py). Nada foi alterado.'
    }

    Write-Host '[3/4] Atualizando o programa e protegendo memorias...'
    $pendentes = Join-Path $raiz "painel_dados\atualizacao_pendente\$carimbo"
    $atualizados = 0; $novos = 0; $guardados = 0
    Get-ChildItem $origem -Recurse -File -Force | ForEach-Object {
        $relativo = $_.FullName.Substring($origem.Length).TrimStart('\', '/')
        $primeira = ($relativo -split '[\\/]')[0]
        if ($primeira -in $ignorar -or $primeira -like 'venv*') { return }
        $destino = Join-Path $raiz $relativo
        $existe = Test-Path $destino
        if ($existe -and (Get-FileHash $destino).Hash -eq (Get-FileHash $_.FullName).Hash) { return }
        if ($existe -and (Protegido $relativo)) {
            # Versao local foi aprendida/ajustada aqui: fica como esta; a nova vai para revisao.
            $alvo = Join-Path $pendentes $relativo
            New-Item -ItemType Directory -Force (Split-Path $alvo -Parent) | Out-Null
            Copy-Item $_.FullName $alvo -Force
            $script:guardados++
            return
        }
        New-Item -ItemType Directory -Force (Split-Path $destino -Parent) | Out-Null
        Copy-Item $_.FullName $destino -Force
        if ($existe) { $script:atualizados++ } else { $script:novos++ }
    }
    if ($temporaria -and (Test-Path $temporaria)) { Remove-Item $temporaria -Recurse -Force }
    Write-Host "      Arquivos atualizados: $atualizados | novos: $novos | memorias/skills preservadas: $guardados"
    if ($guardados -gt 0) {
        Write-Host "      Versoes novas de memorias/skills guardadas em: $pendentes"
        Write-Host '      Peca ao assistente: "junte a atualizacao pendente sem perder nada".'
    }

    Write-Host '[4/4] Conferindo bibliotecas...'
    if (-not $SemPreparar) {
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $raiz 'instalar.ps1')
    if ($LASTEXITCODE -ne 0) { throw "Programa atualizado, mas a preparacao falhou. Backup em $zipBackup" }
    }

    Write-Host ''
    Write-Host 'Atualizacao concluida. Memorias, conversas, anexos e skills foram mantidos.'
    Write-Host "Se algo der errado, o backup completo esta em: $zipBackup"
    exit 0
} catch {
    Write-Host "ERRO: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
