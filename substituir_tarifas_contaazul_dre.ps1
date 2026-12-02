# Troca as tarifas de cartao de NUCLEO MATRIZ e AXT FILIAL do BD-DRE pelas linhas do Contas a pagar do Conta Azul (stage),
# Banco = Conta Azul. Nao atualiza as dinamicas (o usuario atualiza).
# Uso: powershell -File substituir_tarifas_contaazul_dre.ps1 -Alvo <xlsx copia do DRE> -Stage <stage_contaazul.xlsx> -EsperadasExcluir 645 -EsperadasNovas 923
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
  if ($linhas.Count -ne $EsperadasExcluir) { throw "Esperava $EsperadasExcluir a excluir, o stage tem $($linhas.Count). Nada foi alterado." }
  # conferir cada linha: empresa e categoria de tarifa de cartao
  $soma = 0.0
  foreach ($l in $linhas) {
    $cat = [string]$bd.Cells.Item($l,7).Value2
    $emp = [string]$bd.Cells.Item($l,1).Value2
    if (($emp -ne 'NUCLEO MATRIZ' -and $emp -ne 'AXT FILIAL') -or -not $cat.StartsWith('2.04.0')) { throw "Linha $l nao confere (empresa=$emp, categoria=$cat). Nada foi alterado." }
    $soma += [double]$bd.Cells.Item($l,11).Value2
  }
  "linhas a excluir: $($linhas.Count) | soma R$ $([math]::Round($soma,2))"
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
  foreach ($par in @(@('RESUMO','CONTA AZUL TARIFAS RESUMO'), @('EXCLUIDAS','CONTA AZUL TARIFAS EXCLUIDAS'))) {
    $wbS.Worksheets.Item($par[0]).Copy([Type]::Missing, $wb.Worksheets.Item($wb.Worksheets.Count))
    $novo = $wb.Worksheets.Item($wb.Worksheets.Count)
    $novo.Name = $par[1]
    $novo.Rows.Item(1).Font.Bold = $true
    $novo.Rows.Item(1).Interior.Color = 14277081
    $novo.Columns.AutoFit() | Out-Null
  }
  $wb.Worksheets.Item('CONTA AZUL TARIFAS EXCLUIDAS').Range("C:C").NumberFormat = 'dd/mm/yyyy'
  $wb.Worksheets.Item('CONTA AZUL TARIFAS EXCLUIDAS').Range("G:G").NumberFormat = '#,##0.00'
  foreach ($c in 'C','E','G') { $wb.Worksheets.Item('CONTA AZUL TARIFAS RESUMO').Range("${c}:${c}").NumberFormat = '#,##0.00' }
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





