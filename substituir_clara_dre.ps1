# Troca no BD-DRE (Tabela1) as linhas da fatura Clara (NUCLEO MATRIZ, competencia jun/jul) pelas linhas novas do Conta Azul.
# Uso: powershell -File substituir_clara_dre.ps1 -Alvo <xlsx do DRE> -Stage <stage_clara.xlsx>
# O stage tem as abas BD (linhas novas A:M), DEL (numeros de linha da planilha a excluir) e DEPARA.
param(
  [Parameter(Mandatory)][string]$Alvo,
  [Parameter(Mandatory)][string]$Stage
)
$ErrorActionPreference = 'Stop'
function Abrir($app, $caminho, $somenteLeitura) {
  for ($t = 1; $t -le 6; $t++) {
    try {
      $w = $app.Workbooks.Open($caminho, 0, $somenteLeitura)
      if ($w -ne $null) { return $w }
    } catch { }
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
  try { if ($lo.AutoFilter.FilterMode) { $lo.AutoFilter.ShowAllData(); "filtro da tabela limpo" } } catch { }

  # linhas a excluir (conferidas: empresa e competencia jun/jul de 2026)
  $del = $wbS.Worksheets.Item('DEL')
  $nd = $del.UsedRange.Rows.Count - 1
  $linhas = @()
  for ($i = 2; $i -le $nd + 1; $i++) { $linhas += [int]$del.Cells.Item($i,1).Value2 }
  $linhas = $linhas | Sort-Object
  $soma = 0.0
  foreach ($l in $linhas) {
    $emp = $bd.Cells.Item($l,1).Value2
    $comp = [datetime]::FromOADate([double]$bd.Cells.Item($l,2).Value2)
    if ($emp -ne 'NUCLEO MATRIZ' -or $comp.Year -ne 2026 -or ($comp.Month -ne 6 -and $comp.Month -ne 7)) { throw "Linha $l nao confere (empresa=$emp, comp=$comp). Nada foi apagado." }
    $soma += [double]$bd.Cells.Item($l,11).Value2
  }
  "linhas a excluir: $($linhas.Count) | soma R$ $([math]::Round($soma,2))"

  # blocos contiguos, de baixo para cima
  $blocos = @(); $ini = $linhas[0]; $ant = $linhas[0]
  for ($i = 1; $i -lt $linhas.Count; $i++) {
    if ($linhas[$i] -eq $ant + 1) { $ant = $linhas[$i] } else { $blocos += ,@($ini, $ant); $ini = $linhas[$i]; $ant = $linhas[$i] }
  }
  $blocos += ,@($ini, $ant)
  "blocos: $($blocos.Count)"
  foreach ($b in ($blocos | Sort-Object { $_[0] } -Descending)) {
    $bd.Range("A$($b[0]):N$($b[1])").Delete(-4162) | Out-Null
  }
  $ultima = $lo.Range.Row + $lo.Range.Rows.Count - 1
  "ultima linha apos excluir: $ultima"

  # colar as linhas novas
  $sh = $wbS.Worksheets.Item('BD')
  $n = $sh.UsedRange.Rows.Count - 1
  $dados = $sh.Range("A2:M$($n+1)").Value2
  $ini = $ultima + 1; $fim = $ultima + $n
  $lo.Resize($bd.Range("A$($lo.Range.Row):N$fim")) | Out-Null
  $bd.Range("A${ini}:M${fim}").Value2 = $dados
  $bd.Range("B${ini}:C${fim}").NumberFormat = $bd.Range("B$ultima").NumberFormat
  $bd.Range("K${ini}:K${fim}").NumberFormat = $bd.Range("K$ultima").NumberFormat
  $bd.Range("N${ini}:N${fim}").Formula = "=VLOOKUP(G$ini,DeParaCategorias!A:B,2,)"
  "linhas coladas: $n ($ini a $fim)"

  # aba de auditoria
  $ws = $wb.Worksheets.Add([Type]::Missing, $wb.Worksheets.Item($wb.Worksheets.Count))
  $ws.Name = 'CLARA JUN-JUL AJUSTES'
  $ws.Range("A1").Value2 = 'Fatura Clara (NUCLEO MATRIZ, competencia jun/jul 2026): linhas retiradas e linhas novas do Conta Azul'
  $ws.Range("A1").Font.Bold = $true
  $ws.Range("A3").Value2 = 'Linhas excluidas'; $ws.Range("B3").Value2 = $linhas.Count; $ws.Range("C3").Value2 = [math]::Round($soma,2)
  $ws.Range("A4").Value2 = 'Linhas incluidas'; $ws.Range("B4").Value2 = $n
  $ws.Range("C4").Formula = "=SUM('BD-DRE'!K${ini}:K${fim})"
  $ws.Range("A5").Value2 = 'Diferenca (novas - excluidas)'; $ws.Range("C5").Formula = '=C4-C3'
  $ws.Range("C3:C5").NumberFormat = '#,##0.00'
  $ws.Range("A7").Value2 = 'Excluidas = linhas do DRE que casavam (data, descricao e valor) com a fatura Clara dos relatorios originais de jan-jun e julho. Incluidas = relatorio Analise Despesas DRE por competencia (jun e jul), conta Clara - Cartao de Credito.'
  $ws.Columns.Item(1).ColumnWidth = 34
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
