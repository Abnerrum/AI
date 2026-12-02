# Ajusta a folha de outubro no DRE do grupo Nucleo (copia 2026-10-31):
#  1) tira as linhas de lote do Conta Azul (folha de setembro paga em outubro, ja lancada por colaborador em setembro,
#     e os lotes da folha de outubro que serao trocados por colaborador)
#  2) cola as linhas por colaborador (uma por colaborador, competencia 01/10)
#  3) atualiza as dinamicas e grava a aba de auditoria
# Uso: powershell -File folha_dre_outubro.ps1 -Alvo <DRE xlsx> -Linhas <folha_out_linhas.xlsx>
param([Parameter(Mandatory)][string]$Alvo, [Parameter(Mandatory)][string]$Linhas)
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

# empresa | descricao exata | valor | motivo
$alvos = @(
  @('AXT ANAPOLIS',  'Folha de Pagamento',                              -5759.64,  'Lote da folha de outubro, trocado por colaborador'),
  @('AXT ANAPOLIS',  'Folha de Pagamento Samara',                       -1003.90,  'Lote da folha de outubro, trocado por colaborador'),
  @('AXT BURITI',    'Folha de Pagamento',                              -2704.24,  'Lote da folha de outubro, trocado por colaborador'),
  @('AXT MATRIZ',    'Folha de Pagamento 0001 48 Matriz',               -6674.85,  'Lote da folha de outubro, trocado por colaborador'),
  @('AXT MATRIZ',    'Folha de Pagamento FILIAL',                       -66579.94, 'Lote da folha de outubro da Filial (estava na AXT MATRIZ), trocado por colaborador na AXT FILIAL'),
  @('AXT MATRIZ',    'Folha PGTO 09/2026',                              -6499.52,  'Folha de setembro paga em outubro: ja lancada por colaborador em setembro'),
  @('AXT MATRIZ',    'Folha PGTO 09/2026 GOIANIA FILIAL',               -61424.97, 'Folha de setembro (Filial) paga em outubro: ja lancada por colaborador em setembro'),
  @('AXT FILIAL',    'Folha PGTO 09/2026 - Jacilene Costa de Oliveira', -2350.99,  'Folha de setembro paga em outubro: ja lancada por colaborador em setembro'),
  @('NUCLEO MATRIZ', 'Folha de Pagamento',                              -16912.78, 'Folha de setembro paga em outubro: ja lancada por colaborador em setembro')
)

$x = New-Object -ComObject Excel.Application
$x.Visible = $false; $x.DisplayAlerts = $false; $x.ScreenUpdating = $false
Start-Sleep 5
try {
  $wbL = Abrir $x $Linhas $true
  $wb  = Abrir $x $Alvo $false
  Start-Sleep 10
  $bd = $wb.Worksheets.Item('BD-DRE')
  $lo = $bd.ListObjects.Item('Tabela1')
  $primeira = $lo.Range.Row + 1                         # primeira linha de dados
  $ultima   = $lo.Range.Row + $lo.Range.Rows.Count - 1
  "tabela: linhas $primeira a $ultima"

  # a tabela veio de setembro com filtro ligado (Categoria = Fatura do Cartao); o Excel nao apaga linhas de tabela filtrada
  try { if ($lo.AutoFilter.FilterMode) { $lo.AutoFilter.ShowAllData(); "filtro da tabela limpo (estava filtrada por categoria)" } } catch { }

  # 1) localizar linhas a retirar (uma correspondencia exata por item)
  $dados = $bd.Range("A${primeira}:N${ultima}").Value2
  $achadas = @()
  foreach ($a in $alvos) {
    $hit = @()
    for ($i = 1; $i -le $dados.GetLength(0); $i++) {
      if ($dados[$i,1] -ne $a[0]) { continue }
      if ([string]$dados[$i,7] -notlike '2.01.01.01*') { continue }
      if ([string]$dados[$i,10] -ne $a[1]) { continue }
      $valor = [double]($dados[$i,11])
      $esperado = [double]($a[2])
      if ([Math]::Abs($valor - $esperado) -gt 0.005) { continue }
      $d = [DateTime]::FromOADate([double]($dados[$i,2]))
      if ($d.Year -ne 2026 -or $d.Month -ne 10) { continue }
      $hit += $i
    }
    if ($hit.Count -ne 1) { throw "Esperava 1 linha para '$($a[0]) | $($a[1]) | $($a[2])' e achei $($hit.Count). Nada foi alterado." }
    $achadas += ,@($hit[0], $a)
  }
  "linhas a retirar localizadas: " + $achadas.Count

  # guardar copia das linhas retiradas para a aba de auditoria
  $audit = New-Object 'object[,]' ($achadas.Count + 1), 8
  $cab = 'Empresa','Data Competência','Data Baixa','Cliente / Fornecedor','Categoria','description','R$','Motivo da retirada'
  for ($c = 0; $c -lt 8; $c++) { $audit[0,$c] = $cab[$c] }
  $k = 1
  foreach ($h in $achadas) {
    $i = $h[0]
    $audit[$k,0] = $dados[$i,1]; $audit[$k,1] = $dados[$i,2]; $audit[$k,2] = $dados[$i,3]; $audit[$k,3] = $dados[$i,6]
    $audit[$k,4] = $dados[$i,7]; $audit[$k,5] = $dados[$i,10]; $audit[$k,6] = $dados[$i,11]; $audit[$k,7] = $h[1][3]
    $k++
  }

  # apagar de baixo para cima
  foreach ($h in ($achadas | Sort-Object { $_[0] } -Descending)) {
    $lo.ListRows.Item($h[0]).Delete()
  }
  $ultima = $lo.Range.Row + $lo.Range.Rows.Count - 1
  "linhas apos retirar: ultima = $ultima"

  # 2) colar as linhas por colaborador
  $sh = $wbL.Worksheets.Item('BD')
  $n = $sh.UsedRange.Rows.Count - 1
  $novas = $sh.Range("A2:M$($n+1)").Value2
  $ini = $ultima + 1; $fim = $ultima + $n
  $lo.Resize($bd.Range("A$($lo.Range.Row):N$fim")) | Out-Null
  $bd.Range("A${ini}:M${fim}").Value2 = $novas
  $bd.Range("B${ini}:C${fim}").NumberFormat = $bd.Range("B$ultima").NumberFormat
  $bd.Range("K${ini}:K${fim}").NumberFormat = $bd.Range("K$ultima").NumberFormat
  $bd.Range("N${ini}:N${fim}").Formula = "=VLOOKUP(G$ini,DeParaCategorias!A:B,2,)"
  "linhas coladas: $n ($ini a $fim)"

  # 3) auditoria e atualizacao
  $ws = $wb.Worksheets.Add([Type]::Missing, $wb.Worksheets.Item($wb.Worksheets.Count))
  $ws.Name = 'FOLHA OUT AJUSTES'
  $ws.Range("A1").Value2 = 'Folha de outubro: linhas retiradas do BD-DRE (lotes do Conta Azul) e trocadas por colaborador'
  $ws.Range("A1").Font.Bold = $true
  $ws.Range("A3").Resize($achadas.Count + 1, 8).Value2 = $audit
  $ws.Range("A3:H3").Font.Bold = $true; $ws.Range("A3:H3").Interior.Color = 14277081
  $ws.Range("B4:C$(3+$achadas.Count)").NumberFormat = 'dd/mm/yyyy'
  $ws.Range("G4:G$(3+$achadas.Count)").NumberFormat = '#,##0.00'
  $ws.Columns.AutoFit() | Out-Null
  $wb.RefreshAll()
  $x.CalculateUntilAsyncQueriesDone()
  $x.Calculate()
  $wb.Worksheets.Item('BD-DRE').Activate()
  $wb.Save()
  "salvo"
  $wb.Close($false); $wbL.Close($false)
} catch {
  "ERRO: " + $_.Exception.Message
  try { $wb.Close($false) } catch {}
} finally {
  $x.Quit()
  [void][System.Runtime.Interopservices.Marshal]::ReleaseComObject($x)
}

