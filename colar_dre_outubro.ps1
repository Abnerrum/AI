# Cola as linhas de outubro (stage) no BD-DRE (Tabela1) de uma copia do DRE, completa o DeParaCategorias,
# atualiza as dinamicas e acrescenta as abas de transferencias e TXL.
# Uso: powershell -File colar_dre_outubro.ps1 -Alvo <xlsx do DRE copia> -Stage <stage_*.xlsx> -Estilo nucleo|vitoria
param(
  [Parameter(Mandatory)][string]$Alvo,
  [Parameter(Mandatory)][string]$Stage,
  [Parameter(Mandatory)][ValidateSet('nucleo','vitoria')][string]$Estilo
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
  Start-Sleep 10   # o Excel so expoe as planilhas depois de carregar o arquivo grande
  $bd = $wb.Worksheets.Item('BD-DRE')
  $lo = $bd.ListObjects.Item('Tabela1')
  $ultima = $lo.Range.Row + $lo.Range.Rows.Count - 1
  "ultima linha antes: $ultima"

  # 1) colar linhas
  $sh = $wbS.Worksheets.Item('BD')
  $n = $sh.UsedRange.Rows.Count - 1
  $dados = $sh.Range("A2:M$($n+1)").Value2
  $ini = $ultima + 1; $fim = $ultima + $n
  $lo.Resize($bd.Range("A3:N$fim")) | Out-Null
  $bd.Range("A${ini}:M${fim}").Value2 = $dados
  $bd.Range("B${ini}:C${fim}").NumberFormat = $bd.Range("B$ultima").NumberFormat
  $bd.Range("K${ini}:K${fim}").NumberFormat = $bd.Range("K$ultima").NumberFormat
  if ($Estilo -eq 'nucleo') { $f = "=VLOOKUP(G$ini,DeParaCategorias!A:B,2,)" }
  else { $f = "=VLOOKUP(Tabela1[[#This Row],[Categoria]],DeParaCategorias!A:B,2,)" }
  $bd.Range("N${ini}:N${fim}").Formula = $f
  "linhas coladas: $n ($ini a $fim)"

  # 2) DeParaCategorias: acrescenta categorias que nao existem
  $dp = $wb.Worksheets.Item('DeParaCategorias')
  $ult = $dp.Cells($dp.Rows.Count, 1).End(-4162).Row
  $rng = $dp.Range("A1:A$ult")
  $dep = $wbS.Worksheets.Item('DEPARA')
  $nd = $dep.UsedRange.Rows.Count
  $novas = @()
  for ($i = 2; $i -le $nd; $i++) {
    $cat = $dep.Cells.Item($i,1).Value2
    if ($cat -eq $null) { continue }
    $achou = $true
    try { [void]$x.WorksheetFunction.Match($cat, $rng, 0) } catch { $achou = $false }
    if (-not $achou) {
      $grupo = $dep.Cells.Item($i,2).Value2
      $ult++
      $dp.Cells.Item($ult,1).Value2 = $cat
      if ($grupo) { $dp.Cells.Item($ult,2).Value2 = $grupo } else { $dp.Cells.Item($ult,2).Value2 = '(-) Despesas Operacionais' ; $grupo = '(-) Despesas Operacionais [SEM PROPOSTA]' }
      $dp.Cells.Item($ult,3).Value2 = 'NOVA out/2026 - confirmar grupo'
      $dp.Range("A${ult}:C${ult}").Interior.Color = 13431551   # amarelo claro
      $novas += "$cat -> $grupo"
    }
  }
  "categorias novas no DePara: " + $novas.Count
  $novas | % { "   $_" }

  # 3) dinamicas: NAO reatribuir SourceData (quebra o slicer e o Excel grava um arquivo que nao abre).
  #    O Resize da Tabela1 ja estende a fonte em intervalo; so conferimos e avisamos.
  for ($i = 1; $i -le $wb.Worksheets.Count; $i++) {
    $s = $wb.Worksheets.Item($i)
    for ($j = 1; $j -le $s.PivotTables().Count; $j++) {
      $pt = $s.PivotTables().Item($j)
      "dinamica '" + $pt.Name + "' fonte: " + $pt.SourceData
    }
  }
  $wb.RefreshAll()
  $x.CalculateUntilAsyncQueriesDone()
  $x.Calculate()
  "dinamicas atualizadas"

  # 4) abas de transferencias e TXL
  foreach ($par in @(@('TRANSF','TRANSF OUT EXCLUIDAS'), @('TXL','TXL OUT SINALIZADOS'))) {
    $src = $wbS.Worksheets.Item($par[0])
    $src.Copy([Type]::Missing, $wb.Worksheets.Item($wb.Worksheets.Count))
    $novo = $wb.Worksheets.Item($wb.Worksheets.Count)
    $novo.Name = $par[1]
    $novo.Rows.Item(1).Font.Bold = $true
    $novo.Rows.Item(1).Interior.Color = 14277081
    $novo.Columns.AutoFit() | Out-Null
    $novo.Range("C:D").NumberFormat = 'dd/mm/yyyy'
  }
  $wb.Worksheets.Item('BD-DRE').Activate()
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

