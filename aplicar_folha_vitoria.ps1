# Troca as linhas de Salarios (2.01.01.01) do Conta Azul da Vitoria pela folha por colaborador (stage de montar_folha_vitoria.py).
# Uso: powershell -File aplicar_folha_vitoria.ps1 -Alvo <xlsx copia local do DRE Vitoria> -Stage <stage_folha.xlsx> -EsperadasExcluir 56 -EsperadasNovas 432
param(
  [Parameter(Mandatory)][string]$Alvo,
  [Parameter(Mandatory)][string]$Stage,
  [Parameter(Mandatory)][int]$EsperadasExcluir,
  [Parameter(Mandatory)][int]$EsperadasNovas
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
$wb = $null; $wbS = $null
try {
  $wbS = Abrir $x $Stage $true
  $wb  = Abrir $x $Alvo $false
  Start-Sleep 10
  $bd = $wb.Worksheets.Item('BD-DRE'); $lo = $bd.ListObjects.Item('Tabela1')
  $topo = $lo.Range.Row; $ultima = $topo + $lo.Range.Rows.Count - 1
  "tabela: cabecalho na linha $topo, ate a linha $ultima"
  try { if ($lo.AutoFilter.FilterMode) { $lo.AutoFilter.ShowAllData() } } catch { }
  $linhas = Lista $wbS.Worksheets.Item('DEL')
  if ($linhas.Count -ne $EsperadasExcluir) { throw "Esperava $EsperadasExcluir a excluir, o stage tem $($linhas.Count). Nada foi alterado." }
  $soma = 0.0
  foreach ($l in $linhas) {
    $emp = [string]$bd.Cells.Item($l,1).Value2; $cat = [string]$bd.Cells.Item($l,7).Value2; $tp = [string]$bd.Cells.Item($l,15).Value2
    if (($emp -ne 'TXM VITORIA' -and $emp -ne 'AXT VITORIA') -or -not $cat.StartsWith('2.01.01.01') -or $tp -ne 'Despesas') { throw "Linha $l nao confere (empresa=$emp, categoria=$cat, tipo=$tp). Nada foi alterado." }
    $soma += [double]$bd.Cells.Item($l,11).Value2
  }
  "linhas a excluir: $($linhas.Count) | soma R$ $([math]::Round($soma,2))"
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
      $lo.Resize($bd.Range("A${topo}:O$($b[0]-1)")) | Out-Null
      $bd.Range("A$($b[0]):O$($b[1])").Clear() | Out-Null
    } else {
      $bd.Range("A$($b[0]):O$($b[1])").Delete(-4162) | Out-Null
    }
  }
  $ultima = $topo + $lo.Range.Rows.Count - 1
  "ultima linha apos excluir: $ultima"
  $sh = $wbS.Worksheets.Item('BD'); $n = $sh.UsedRange.Rows.Count - 1
  if ($n -ne $EsperadasNovas) { throw "Esperava $EsperadasNovas linhas novas, o stage tem $n." }
  $ini = $ultima + 1; $fim = $ultima + $n
  $lo.Resize($bd.Range("A${topo}:O${fim}")) | Out-Null
  $sh.Range("A2:M$($n+1)").Copy() | Out-Null
  $bd.Range("A${ini}").PasteSpecial(-4163) | Out-Null
  $bd.Range("B${ini}:C${fim}").NumberFormat = $bd.Range("B$ultima").NumberFormat
  $bd.Range("K${ini}:K${fim}").NumberFormat = $bd.Range("K$ultima").NumberFormat
  $bd.Range("N${ini}:N${fim}").Formula = "=VLOOKUP(G$ini,DeParaCategorias!A:B,2,)"
  $bd.Range("O${ini}:O${fim}").Value2 = 'Despesas'
  "linhas coladas: $n ($ini a $fim)"
  foreach ($par in @(@('CLASSIFICACAO','VITORIA FOLHA CLASSIFICACAO'), @('RESUMO','VITORIA FOLHA RESUMO'))) {
    $wbS.Worksheets.Item($par[0]).Copy([Type]::Missing, $wb.Worksheets.Item($wb.Worksheets.Count))
    $novo = $wb.Worksheets.Item($wb.Worksheets.Count); $novo.Name = $par[1]
    $novo.Rows.Item(1).Font.Bold = $true; $novo.Rows.Item(1).Interior.Color = 14277081; $novo.Columns.AutoFit() | Out-Null
  }
  $x.Calculate(); $bd.Activate(); $wb.Save()
  "salvo: " + $Alvo
} catch {
  "ERRO: " + $_.Exception.Message
  "em: " + $_.InvocationInfo.PositionMessage
} finally {
  try { if ($wb) { $wb.Close($false) } } catch { }
  try { if ($wbS) { $wbS.Close($false) } } catch { }
  $x.Quit(); [void][System.Runtime.Interopservices.Marshal]::ReleaseComObject($x)
}
