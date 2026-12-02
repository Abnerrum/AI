# Aplica a base por vencimento no DRE da Vitoria (copia local do DRE atual): apaga as despesas antigas, cola as novas, cria a coluna O
# (Despesa/Receita), completa o DeParaCategorias e acrescenta as abas de conferencia. Nao atualiza as dinamicas (o usuario atualiza).
# Uso: powershell -File aplicar_dre_vitoria_base.ps1 -Alvo <xlsx copia local> -Stage <stage_vitoria.xlsx> -EsperadasExcluir 3308 -EsperadasNovas 3885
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
  $bd = $wb.Worksheets.Item('BD-DRE')
  $lo = $bd.ListObjects.Item('Tabela1')
  $topo = $lo.Range.Row
  $ultima = $topo + $lo.Range.Rows.Count - 1
  "tabela: cabecalho na linha $topo, ate a linha $ultima"
  try { if ($lo.AutoFilter.FilterMode) { $lo.AutoFilter.ShowAllData(); "filtro limpo" } } catch { }

  $linhas = Lista $wbS.Worksheets.Item('DEL')
  if ($linhas.Count -ne $EsperadasExcluir) { throw "Esperava $EsperadasExcluir a excluir, o stage tem $($linhas.Count). Nada foi alterado." }
  $soma = 0.0
  foreach ($l in $linhas) {
    $emp = [string]$bd.Cells.Item($l,1).Value2
    $tp  = [string]$bd.Cells.Item($l,4).Value2
    if (($emp -ne 'TXM VITORIA' -and $emp -ne 'AXT VITORIA') -or $tp -ne 'Despesas') { throw "Linha $l nao confere (empresa=$emp, tipo=$tp). Nada foi alterado." }
    $soma += [double]$bd.Cells.Item($l,11).Value2
  }
  "linhas a excluir: $($linhas.Count) | soma R$ $([math]::Round($soma,2))"

  # exclusao em blocos, de baixo para cima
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
      $lo.Resize($bd.Range("A${topo}:N$($b[0]-1)")) | Out-Null
      $bd.Range("A$($b[0]):N$($b[1])").Clear() | Out-Null
    } else {
      $bd.Range("A$($b[0]):N$($b[1])").Delete(-4162) | Out-Null
    }
  }
  $ultima = $topo + $lo.Range.Rows.Count - 1
  "ultima linha apos excluir (so receitas): $ultima"

  # coluna O (Despesa/Receita): receitas que ficaram
  $lo.Resize($bd.Range("A${topo}:O${ultima}")) | Out-Null
  $bd.Range("O$topo").Value2 = 'Despesa/Receita'
  $bd.Range("O$($topo+1):O${ultima}").Value2 = 'Receitas'

  # colar as despesas novas
  $sh = $wbS.Worksheets.Item('BD')
  $n = $sh.UsedRange.Rows.Count - 1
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

  # DeParaCategorias: categorias novas (propostas no stage)
  $dp = $wb.Worksheets.Item('DeParaCategorias')
  $ult = $dp.Cells($dp.Rows.Count, 1).End(-4162).Row
  $rng = $dp.Range("A1:A$ult")
  $ds = $wbS.Worksheets.Item('DEPARA_NOVAS')
  $nd = $ds.UsedRange.Rows.Count
  $novas = @()
  for ($i = 2; $i -le $nd; $i++) {
    $cat = $ds.Cells.Item($i,1).Value2
    if ($cat -eq $null) { continue }
    $achou = $true
    try { [void]$x.WorksheetFunction.Match($cat, $rng, 0) } catch { $achou = $false }
    if (-not $achou) {
      $grupo = $ds.Cells.Item($i,2).Value2
      $ult++
      $dp.Cells.Item($ult,1).Value2 = $cat
      if ($grupo) { $dp.Cells.Item($ult,2).Value2 = $grupo } else { $dp.Cells.Item($ult,2).Value2 = '(-) Despesas Operacionais'; $grupo = '(-) Despesas Operacionais [SEM PROPOSTA]' }
      $dp.Cells.Item($ult,3).Value2 = 'NOVA nov/2026 - confirmar grupo'
      $dp.Range("A${ult}:C${ult}").Interior.Color = 13431551
      $novas += "$cat -> $grupo"
    }
  }
  "categorias novas no DePara: " + $novas.Count
  $novas | % { "   $_" }

  # abas de conferencia
  foreach ($par in @(@('RESUMO','VITORIA RESUMO'), @('EXCLUIDAS','VITORIA EXCLUIDAS'), @('FOLHA_CA','FOLHA CA PENDENTE'), @('TXL','TXL SINALIZADOS'))) {
    $wbS.Worksheets.Item($par[0]).Copy([Type]::Missing, $wb.Worksheets.Item($wb.Worksheets.Count))
    $novo = $wb.Worksheets.Item($wb.Worksheets.Count)
    $novo.Name = $par[1]
    $novo.Rows.Item(1).Font.Bold = $true
    $novo.Rows.Item(1).Interior.Color = 14277081
    $novo.Columns.AutoFit() | Out-Null
  }
  $x.Calculate()
  $bd.Activate()
  $wb.Save()
  "salvo: " + $Alvo
} catch {
  "ERRO: " + $_.Exception.Message
  "em: " + $_.InvocationInfo.PositionMessage
} finally {
  try { if ($wb) { $wb.Close($false) } } catch { }
  try { if ($wbS) { $wbS.Close($false) } } catch { }
  $x.Quit()
  [void][System.Runtime.Interopservices.Marshal]::ReleaseComObject($x)
}
