# Ago-out/2026: exclui do BD-DRE (Tabela1) as linhas listadas na aba DEL do stage (compras Clara antigas + faturas de cartao)
# e cola as linhas novas (aba BD do stage, Banco = "Cartao Clara", competencia = vencimento da fatura).
# Uso: powershell -File substituir_clara_dre_v3.ps1 -Alvo <xlsx do DRE> -Stage <stage_clara_v3.xlsx> -EsperadasExcluir 289 -EsperadasNovas 1005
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
$x = New-Object -ComObject Excel.Application
$x.Visible = $false; $x.DisplayAlerts = $false; $x.ScreenUpdating = $false
Start-Sleep 5
try {
  $wbS = Abrir $x $Stage $true
  $wb  = Abrir $x $Alvo $false
  Start-Sleep 10
  $bd = $wb.Worksheets.Item('BD-DRE')
  $lo = $bd.ListObjects.Item('Tabela1')
  $primeira = $lo.Range.Row + 1
  $ultima   = $lo.Range.Row + $lo.Range.Rows.Count - 1
  "tabela: linhas $primeira a $ultima"
  try { if ($lo.AutoFilter.FilterMode) { $lo.AutoFilter.ShowAllData(); "filtro limpo" } } catch { }

  $del = $wbS.Worksheets.Item('DEL')
  $nd = $del.UsedRange.Rows.Count - 1
  $linhas = @()
  for ($i = 2; $i -le $nd + 1; $i++) { $linhas += [int]$del.Cells.Item($i,1).Value2 }
  $linhas = @($linhas | Sort-Object)
  if ($linhas.Count -ne $EsperadasExcluir) { throw "Esperava $EsperadasExcluir linhas a excluir, o stage tem $($linhas.Count). Nada foi apagado." }
  $soma = 0.0
  foreach ($l in $linhas) {
    $emp = $bd.Cells.Item($l,1).Value2
    $dv = $bd.Cells.Item($l,2).Value2
    $comp = [datetime]::FromOADate([double]$dv)
    if ($emp -ne 'NUCLEO MATRIZ' -or $comp.Year -ne 2026 -or $comp.Month -lt 8 -or $comp.Month -gt 10) { throw "Linha $l nao confere (empresa=$emp, comp=$comp). Nada foi apagado." }
    $vv = $bd.Cells.Item($l,11).Value2
    $soma += [double]$vv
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
      $lo.Resize($bd.Range("A$($lo.Range.Row):N$($b[0]-1)")) | Out-Null
      $bd.Range("A$($b[0]):N$($b[1])").Clear() | Out-Null
    } else {
      $bd.Range("A$($b[0]):N$($b[1])").Delete(-4162) | Out-Null
    }
  }
  $ultima = $lo.Range.Row + $lo.Range.Rows.Count - 1
  "ultima linha apos excluir: $ultima"

  $sh = $wbS.Worksheets.Item('BD')
  $n = $sh.UsedRange.Rows.Count - 1
  if ($n -ne $EsperadasNovas) { throw "Esperava $EsperadasNovas linhas novas, o stage tem $n." }
  $dados = $sh.Range("A2:M$($n+1)").Value2
  $ini = $ultima + 1; $fim = $ultima + $n
  $lo.Resize($bd.Range("A$($lo.Range.Row):N$fim")) | Out-Null
  $bd.Range("A${ini}:M${fim}").Value2 = $dados
  $bd.Range("B${ini}:C${fim}").NumberFormat = $bd.Range("B$ultima").NumberFormat
  $bd.Range("K${ini}:K${fim}").NumberFormat = $bd.Range("K$ultima").NumberFormat
  $bd.Range("N${ini}:N${fim}").Formula = "=VLOOKUP(G$ini,DeParaCategorias!A:B,2,)"
  "linhas coladas: $n ($ini a $fim)"

  $ws = $wb.Worksheets.Item('CLARA JUN-JUL AJUSTES')
  $ws.Range("A15").Value2 = 'AGO-OUT/2026 (12/11/2026): fatura Clara por VENCIMENTO (igual ao Contas a pagar); inclui exclusao das faturas pagas de cartao em 01/10'
  $ws.Range("A15").Font.Bold = $true
  $ws.Range("A16").Value2 = 'Linhas excluidas (compras Clara antigas + fatura Clara R$ 39.304,13 + cartao Banco do Brasil R$ 88.638,16)'; $ws.Range("B16").Value2 = $linhas.Count; $ws.Range("C16").Value2 = [math]::Round($soma,2)
  $ws.Range("A17").Value2 = 'Linhas incluidas (Banco = Cartao Clara)'; $ws.Range("B17").Value2 = $n; $ws.Range("C17").Formula = "=SUM('BD-DRE'!K${ini}:K${fim})"
  $ws.Range("A18").Value2 = 'Fatura 15/08'; $ws.Range("B18").Formula = "=COUNTIFS('BD-DRE'!B${ini}:B${fim},DATE(2026,8,15))"; $ws.Range("C18").Formula = "=SUMIFS('BD-DRE'!K${ini}:K${fim},'BD-DRE'!B${ini}:B${fim},DATE(2026,8,15))"
  $ws.Range("A19").Value2 = 'Fatura 15/09 (em aberto)'; $ws.Range("B19").Formula = "=COUNTIFS('BD-DRE'!B${ini}:B${fim},DATE(2026,9,15))"; $ws.Range("C19").Formula = "=SUMIFS('BD-DRE'!K${ini}:K${fim},'BD-DRE'!B${ini}:B${fim},DATE(2026,9,15))"
  $ws.Range("A20").Value2 = 'Fatura 15/10'; $ws.Range("B20").Formula = "=COUNTIFS('BD-DRE'!B${ini}:B${fim},DATE(2026,10,15))"; $ws.Range("C20").Formula = "=SUMIFS('BD-DRE'!K${ini}:K${fim},'BD-DRE'!B${ini}:B${fim},DATE(2026,10,15))"
  $ws.Range("C16:C20").NumberFormat = '#,##0.00'
  $wb.RefreshAll()
  $x.CalculateUntilAsyncQueriesDone()
  $x.Calculate()
  "dinamicas atualizadas"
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
