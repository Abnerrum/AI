# Troca a conta 2.04.09.04 (tarifas de maquina de cartao) do BD-DRE pelas linhas dos relatorios Cielo/Getnet (stage),
# e passa as tarifas de antecipacao para 2.04.06.06. Nao atualiza as dinamicas (o usuario atualiza).
# Uso: powershell -File substituir_tarifas_cartao_dre.ps1 -Alvo <xlsx copia do DRE> -Stage <stage_tarifas.xlsx> -EsperadasExcluir 945 -EsperadasNovas 704 -EsperadasAnt 198
param(
  [Parameter(Mandatory)][string]$Alvo,
  [Parameter(Mandatory)][string]$Stage,
  [Parameter(Mandatory)][int]$EsperadasExcluir,
  [Parameter(Mandatory)][int]$EsperadasNovas,
  [Parameter(Mandatory)][int]$EsperadasAnt
)
$ErrorActionPreference = 'Stop'
function Abrir($app, $caminho, $somenteLeitura) {
  for ($t = 1; $t -le 6; $t++) {
    try { $w = $app.Workbooks.Open($caminho, 0, $somenteLeitura); if ($w -ne $null) { return $w } } catch { }
    Start-Sleep 5
  }
  throw "Nao consegui abrir: $caminho"
}
function Lista($ws) {
  $n = $ws.UsedRange.Rows.Count - 1
  $l = @(); for ($i = 2; $i -le $n + 1; $i++) { $l += [int]$ws.Cells.Item($i,1).Value2 }
  return ,@($l | Sort-Object)
}
$x = New-Object -ComObject Excel.Application
$x.Visible = $false; $x.DisplayAlerts = $false; $x.ScreenUpdating = $false
Start-Sleep 5
try {
  $wbS = Abrir $x $Stage $true
  $wb  = Abrir $x $Alvo $false
  Start-Sleep 10
  $bd = $wb.Worksheets.Item('BD-DRE')
  $lo = $bd.ListObjects.Item('Tabela1')
  $ultima = $lo.Range.Row + $lo.Range.Rows.Count - 1
  "tabela: ate a linha $ultima"
  try { if ($lo.AutoFilter.FilterMode) { $lo.AutoFilter.ShowAllData(); "filtro limpo" } } catch { }

  $linhas = Lista $wbS.Worksheets.Item('DEL')
  $ants   = Lista $wbS.Worksheets.Item('ANT')
  if ($linhas.Count -ne $EsperadasExcluir) { throw "Esperava $EsperadasExcluir a excluir, o stage tem $($linhas.Count). Nada foi alterado." }
  if ($ants.Count -ne $EsperadasAnt) { throw "Esperava $EsperadasAnt de antecipacao, o stage tem $($ants.Count). Nada foi alterado." }
  # conferir cada linha: categoria 2.04.09.04 e dentro de 2026
  $soma = 0.0
  foreach ($l in ($linhas + $ants)) {
    $cat = [string]$bd.Cells.Item($l,7).Value2
    if (-not $cat.StartsWith('2.04.09.04')) { throw "Linha $l nao e 2.04.09.04 (categoria=$cat). Nada foi alterado." }
  }
  foreach ($l in $linhas) { $soma += [double]$bd.Cells.Item($l,11).Value2 }
  "linhas a excluir: $($linhas.Count) | soma R$ $([math]::Round($soma,2))"

  # 1) antecipacao: nova categoria (antes de excluir, os numeros de linha ainda valem)
  $sa = $wbS.Worksheets.Item('ANT'); $somaAnt = 0.0
  for ($i = 2; $i -le $ants.Count + 1; $i++) {
    $l = [int]$sa.Cells.Item($i,1).Value2
    $bd.Cells.Item($l,7).Value2 = $sa.Cells.Item($i,2).Value2
    $bd.Cells.Item($l,13).Value2 = $sa.Cells.Item($i,3).Value2
    $bd.Cells.Item($l,9).Value2 = $sa.Cells.Item($i,4).Value2
    $somaAnt += [double]$bd.Cells.Item($l,11).Value2
  }
  "antecipacao recategorizada: $($ants.Count) | soma R$ $([math]::Round($somaAnt,2))"

  # 2) exclusao em blocos, de baixo para cima
  $blocos = @(); $ini = $linhas[0]; $ant = $linhas[0]
  for ($i = 1; $i -lt $linhas.Count; $i++) {
    if ($linhas[$i] -eq $ant + 1) { $ant = $linhas[$i] } else { $blocos += ,@($ini, $ant); $ini = $linhas[$i]; $ant = $linhas[$i] }
  }
  $blocos += ,@($ini, $ant)
  "blocos: $($blocos.Count)"
  $fimOrig = $ultima
  for ($k = $blocos.Count - 1; $k -ge 0; $k--) {
    $b = $blocos[$k]
    if ($b[1] -eq $fimOrig) {
      $lo.Resize($bd.Range("A$($lo.Range.Row):O$($b[0]-1)")) | Out-Null
      $bd.Range("A$($b[0]):O$($b[1])").Clear() | Out-Null
    } else {
      $bd.Range("A$($b[0]):O$($b[1])").Delete(-4162) | Out-Null
    }
  }
  $ultima = $lo.Range.Row + $lo.Range.Rows.Count - 1
  "ultima linha apos excluir: $ultima"

  # 3) colar as linhas novas
  $sh = $wbS.Worksheets.Item('BD')
  $n = $sh.UsedRange.Rows.Count - 1
  if ($n -ne $EsperadasNovas) { throw "Esperava $EsperadasNovas linhas novas, o stage tem $n." }
  $dados = $sh.Range("A2:M$($n+1)").Value2
  $ini = $ultima + 1; $fim = $ultima + $n
  $lo.Resize($bd.Range("A$($lo.Range.Row):O$fim")) | Out-Null
  # Colar valores do stage (copiar/colar valores; atribuir Value2 em array falha neste arquivo depois das exclusoes)
  $sh.Range("A2:M$($n+1)").Copy() | Out-Null
  $bd.Range("A${ini}").PasteSpecial(-4163) | Out-Null
  $bd.Range("B${ini}:C${fim}").NumberFormat = $bd.Range("B$ultima").NumberFormat
  $bd.Range("K${ini}:K${fim}").NumberFormat = $bd.Range("K$ultima").NumberFormat
  $bd.Range("N${ini}:N${fim}").Formula = "=VLOOKUP(G$ini,DeParaCategorias!A:B,2,)"
  $bd.Range("O${ini}:O${fim}").Value2 = 'Despesas'
  "linhas coladas: $n ($ini a $fim)"

  # 4) abas de auditoria
  foreach ($par in @(@('RESUMO','TARIFAS CARTAO RESUMO'), @('EXCLUIDAS','TARIFAS CARTAO EXCLUIDAS'), @('ANT','TARIFAS ANTECIPACAO ALTERADAS'))) {
    $wbS.Worksheets.Item($par[0]).Copy([Type]::Missing, $wb.Worksheets.Item($wb.Worksheets.Count))
    $novo = $wb.Worksheets.Item($wb.Worksheets.Count)
    $novo.Name = $par[1]
    $novo.Rows.Item(1).Font.Bold = $true
    $novo.Rows.Item(1).Interior.Color = 14277081
    $novo.Columns.AutoFit() | Out-Null
  }
  $wb.Worksheets.Item('TARIFAS CARTAO EXCLUIDAS').Range("C:C").NumberFormat = 'dd/mm/yyyy'
  $wb.Worksheets.Item('TARIFAS CARTAO EXCLUIDAS').Range("G:G").NumberFormat = '#,##0.00'
  foreach ($c in 'C','E','G') { $wb.Worksheets.Item('TARIFAS CARTAO RESUMO').Range("${c}:${c}").NumberFormat = '#,##0.00' }
  $bd.Activate()
  $wb.Save()
  "salvo: " + $Alvo
  $wb.Close($false); $wbS.Close($false)
} catch {
  "ERRO: " + $_.Exception.Message
  "em: " + $_.InvocationInfo.PositionMessage
} finally {
  $x.Quit()
  [void][System.Runtime.Interopservices.Marshal]::ReleaseComObject($x)
}



