# Ajustes finais no DRE Nucleo de outubro: centro de custo de 3 colaboradores da AXT FILIAL e categoria Multas e Infracoes no DePara.
param([Parameter(Mandatory)][string]$Alvo)
$ErrorActionPreference = 'Stop'
function Abrir($app, $caminho, $somenteLeitura) {
  for ($t = 1; $t -le 6; $t++) {
    try { $w = $app.Workbooks.Open($caminho, 0, $somenteLeitura); if ($w -ne $null) { return $w } } catch { }
    Start-Sleep 5
  }
  throw "Nao consegui abrir: $caminho"
}
$ajustes = @{
  'AMANDA BORGES LOPES'                  = 'APOIO ADMINISTRATIVO'
  'CARLOS MAGNOS VAZ BOTELHO'            = 'VIA DIGITAL'
  'FRANCISCA DAS CHAGAS SOUSA MAGALHAES' = 'VIA DIGITAL'
}
$x = New-Object -ComObject Excel.Application
$x.Visible = $false; $x.DisplayAlerts = $false; $x.ScreenUpdating = $false
Start-Sleep 5
try {
  $wb = Abrir $x $Alvo $false
  Start-Sleep 10
  $bd = $wb.Worksheets.Item('BD-DRE'); $lo = $bd.ListObjects.Item('Tabela1')
  $ini = $lo.Range.Row + 1; $fim = $lo.Range.Row + $lo.Range.Rows.Count - 1
  $dados = $bd.Range("A${ini}:N${fim}").Value2
  $feitos = 0; $catMulta = $null
  for ($i = 1; $i -le $dados.GetLength(0); $i++) {
    $emp = $dados[$i,1]; $cli = [string]$dados[$i,6]; $cat = [string]$dados[$i,7]
    if ($emp -eq 'AXT FILIAL' -and $ajustes.ContainsKey($cli) -and $cat -like '2.01.01.01*') {
      $d = [DateTime]::FromOADate([double]($dados[$i,2]))
      if ($d.Month -eq 10) { $bd.Cells.Item($ini + $i - 1, 8).Value2 = $ajustes[$cli]; $feitos++ }
    }
    if ($cat -like '2.04.07.07 Multas e Infra*' -and $catMulta -eq $null) { $catMulta = $cat }
  }
  "centros de custo ajustados: $feitos"
  # DePara
  $dp = $wb.Worksheets.Item('DeParaCategorias')
  $ult = $dp.Cells($dp.Rows.Count, 1).End(-4162).Row
  $ja = $true
  try { [void]$x.WorksheetFunction.Match($catMulta, $dp.Range("A1:A$ult"), 0) } catch { $ja = $false }
  if (-not $ja) {
    $ult++
    $dp.Cells.Item($ult,1).Value2 = $catMulta
    $dp.Cells.Item($ult,2).Value2 = '(-) Despesas Operacionais'
    $dp.Cells.Item($ult,3).Value2 = 'NOVA nov/2026 - Multas e Infracoes (confirmado pelo usuario)'
    $dp.Range("A${ult}:C${ult}").Interior.Color = 13431551
    "DePara: incluida '$catMulta' -> (-) Despesas Operacionais"
  } else { "DePara: categoria ja existia" }
  $wb.RefreshAll(); $x.CalculateUntilAsyncQueriesDone(); $x.Calculate()
  $wb.Worksheets.Item('BD-DRE').Activate()
  $wb.Save(); "salvo"
  $wb.Close($false)
} catch { "ERRO: " + $_.Exception.Message; try { $wb.Close($false) } catch {} }
finally { $x.Quit(); [void][System.Runtime.Interopservices.Marshal]::ReleaseComObject($x) }
