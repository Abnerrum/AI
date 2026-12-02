# Troca as linhas com Banco = "Cartao Clara" do BD-DRE (Tabela1) pelas linhas do stage (fatura Clara por vencimento, 748 linhas).
# Uso: powershell -File substituir_clara_dre_v2.ps1 -Alvo <xlsx do DRE> -Stage <stage_clara_v2.xlsx> -Esperadas 1508
param(
  [Parameter(Mandatory)][string]$Alvo,
  [Parameter(Mandatory)][string]$Stage,
  [Parameter(Mandatory)][int]$Esperadas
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

  # localizar as linhas "Cartao Clara" (coluna I) e conferir empresa/competencia
  $col = $bd.Range("A${primeira}:I${ultima}").Value2
  $linhas = @(); $soma = 0.0
  $vals = $bd.Range("K${primeira}:K${ultima}").Value2
  $alvoBanco = 'Cart' + [char]0xE3 + 'o Clara'   # evita problema de codificacao do arquivo .ps1
  for ($i = 1; $i -le $col.GetLength(0); $i++) {
    if ($col[$i,9] -eq $alvoBanco) {
      $dv = $col[$i,2]
      $comp = [datetime]::FromOADate([double]$dv)
      if ($col[$i,1] -ne 'NUCLEO MATRIZ' -or $comp.Year -ne 2026 -or ($comp.Month -ne 6 -and $comp.Month -ne 7)) { throw "Linha $($primeira+$i-1) nao confere ($($col[$i,1]) $comp). Nada foi apagado." }
      $vv = $vals[$i,1]
      $linhas += ($primeira + $i - 1); $soma += [double]$vv
    }
  }
  "linhas Cartao Clara encontradas: $($linhas.Count) | soma R$ $([math]::Round($soma,2))"
  if ($linhas.Count -ne $Esperadas) { throw "Esperava $Esperadas linhas e achei $($linhas.Count). Nada foi apagado." }

  $blocos = @(); $ini = $linhas[0]; $ant = $linhas[0]
  for ($i = 1; $i -lt $linhas.Count; $i++) {
    if ($linhas[$i] -eq $ant + 1) { $ant = $linhas[$i] } else { $blocos += ,@($ini, $ant); $ini = $linhas[$i]; $ant = $linhas[$i] }
  }
  $blocos += ,@($ini, $ant)
  "blocos: $($blocos.Count)"
  $fimOrig = $ultima
  for ($k = $blocos.Count - 1; $k -ge 0; $k--) {   # de baixo para cima (blocos ja estao em ordem crescente)
    $b = $blocos[$k]
    "bloco $($b[0]) a $($b[1])"
    if ($b[1] -eq $fimOrig) {
      # bloco no fim da tabela: o Excel recusa apagar; encolhe a tabela e limpa as celulas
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
  $dados = $sh.Range("A2:M$($n+1)").Value2
  $ini = $ultima + 1; $fim = $ultima + $n
  $lo.Resize($bd.Range("A$($lo.Range.Row):N$fim")) | Out-Null
  $bd.Range("A${ini}:M${fim}").Value2 = $dados
  $bd.Range("B${ini}:C${fim}").NumberFormat = $bd.Range("B$ultima").NumberFormat
  $bd.Range("K${ini}:K${fim}").NumberFormat = $bd.Range("K$ultima").NumberFormat
  $bd.Range("N${ini}:N${fim}").Formula = "=VLOOKUP(G$ini,DeParaCategorias!A:B,2,)"
  "linhas coladas: $n ($ini a $fim)"

  # auditoria (acrescenta bloco na aba existente)
  $ws = $wb.Worksheets.Item('CLARA JUN-JUL AJUSTES')
  $ws.Range("A9").Value2 = 'CORRECAO (12/11/2026): base trocada para a fatura Clara por VENCIMENTO (igual ao Contas a pagar do Conta Azul)'
  $ws.Range("A9").Font.Bold = $true
  $ws.Range("A10").Value2 = 'Linhas retiradas (Cartao Clara da troca anterior)'; $ws.Range("B10").Value2 = $linhas.Count; $ws.Range("C10").Value2 = [math]::Round($soma,2)
  $ws.Range("A11").Value2 = 'Linhas incluidas (competencia = vencimento da fatura)'; $ws.Range("B11").Value2 = $n; $ws.Range("C11").Formula = "=SUM('BD-DRE'!K${ini}:K${fim})"
  $ws.Range("A12").Value2 = 'Fatura 15/06'; $ws.Range("B12").Formula = "=COUNTIFS('BD-DRE'!B${ini}:B${fim},DATE(2026,6,15))"; $ws.Range("C12").Formula = "=SUMIFS('BD-DRE'!K${ini}:K${fim},'BD-DRE'!B${ini}:B${fim},DATE(2026,6,15))"
  $ws.Range("A13").Value2 = 'Fatura 15/07'; $ws.Range("B13").Formula = "=COUNTIFS('BD-DRE'!B${ini}:B${fim},DATE(2026,7,15))"; $ws.Range("C13").Formula = "=SUMIFS('BD-DRE'!K${ini}:K${fim},'BD-DRE'!B${ini}:B${fim},DATE(2026,7,15))"
  $ws.Range("C10:C13").NumberFormat = '#,##0.00'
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
