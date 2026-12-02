"""Gera 'Folha Outubro - Conferencia e Classificacao.xlsx' (mesmo formato da planilha de fev a set).
Uso: python -I gerar_conferencia_folha_outubro.py <folha_out_linhas.xlsx> <saida.xlsx>
"""
import sys, openpyxl
from openpyxl.styles import Font, PatternFill

linhas_xlsx, saida = sys.argv[1:3]
wl = openpyxl.load_workbook(linhas_xlsx, read_only=True).active
linhas = [r for r in list(wl.iter_rows(values_only=True))[1:] if r[0]]

wb = openpyxl.Workbook()
c = wb.active
c.title = "Conferencia"
c.append(["Empresa", "Competência", "Folha no PDF (líquido, sem pró-labore)", "Lançado antes (lote do Conta Azul)",
          "Diferença (novo - antes)", "Observação"])
conf = [
    ("AXT ANAPOLIS", 6763.54, 6763.54, "Lotes de 5.759,64 + 1.003,90 (Samara) trocados por 4 colaboradores. PDF lido por imagem."),
    ("AXT BURITI", 2704.24, 2704.24, "Lote trocado por 2 colaboradores."),
    ("AXT FILIAL", 70872.05, 66579.94, "Lote de 66.579,94 estava na AXT MATRIZ. Diferença de 4.292,11 = Jacilene (3.982,50) + Erick Gabriel Monteiro Tosta (309,61), pagos por PIX (confirmado pelo usuário)."),
    ("AXT MATRIZ", 6674.85, 6674.85, "Lote trocado por 3 colaboradores. Gratificação 40% do Gerwisley (1.661,26) mantida à parte em Salários."),
    ("NUCLEO MATRIZ", 18861.45, 0.0, "Sem lote de outubro no Conta Azul (a linha de 16.912,78 era a folha de setembro, já lançada em setembro)."),
    ("AXT VITORIA", 45587.17, 45587.17, "Sem alteração (lotes + Eliezer pago por PIX fecham com os PDFs Filial 43.745,06 e Matriz 1.842,11)."),
    ("TXM VITORIA", 13263.73, 13263.73, "Sem alteração (lote + Kelvin pago por PIX fecham com o PDF)."),
]
for emp, pdf, antes, obs in conf:
    c.append([emp, "10/2026", pdf, antes, round(pdf - antes, 2), obs])

k = wb.create_sheet("Classificacao")
k.append(["Empresa", "Colaborador", "Centro de custo", "Origem da classificação", "Líquido (R$)"])
for r in sorted(linhas, key=lambda r: (r[0], r[5])):
    k.append([r[0], r[5], r[7], r[13], -r[10]])

p = wb.create_sheet("Pendencias")
p.append(["Item", "Observação"])
for item, obs in [
    ("Folha de setembro paga em outubro", "Linhas 'Folha PGTO 09/2026' (e o lote do NUCLEO MATRIZ de 16.912,78) saíram da competência de outubro: já estão por colaborador em setembro. Ver aba FOLHA OUT AJUSTES no DRE."),
    ("Pró-labores", "Excluídos da série (Tarcisio e Lidiane), como em fev–set."),
    ("Líquido zero", "Colaboradores com líquido zero (afastados/demitidos) não geram linha: 9 na AXT FILIAL e 1 no NUCLEO MATRIZ."),
    ("Baixa nas linhas novas", "Herdada do lote (06/11/2026) para ANAPOLIS, BURITI, AXT FILIAL e AXT MATRIZ; em branco no NUCLEO MATRIZ (sem lote)."),
    ("Centro de custo provisório", "Amanda Borges Lopes = Apoio Administrativo; Carlos Magnos e Francisca das Chagas = VIA DIGITAL (mesmo do Yhago), conforme o usuário."),
    ("Jacilene (AXT FILIAL)", "Adiantamento de 1.000,00 pago em 14/10 mantido: o PDF desconta só 500,00 do líquido (3.982,50), então não há dupla contagem."),
    ("AXT FILIAL", "Diferença de 4.292,11 entre o PDF (70.872,05) e o lote (66.579,94) explicada: Jacilene (3.982,50) e Erick Gabriel Monteiro Tosta (309,61) foram pagos por PIX. Samara (AXT ANAPOLIS) também por PIX, já lançada à parte."),
    ("AXT VIA e NUCLEO FILIAL", "Sem PDF de outubro na pasta; operações em encerramento (informado pelo usuário). Mantidos sem folha por colaborador."),
]:
    p.append([item, obs])
bold = Font(bold=True)
cinza = PatternFill("solid", fgColor="D9D9D9")
for ws in (c, k, p):
    for cell in ws[1]:
        cell.font = bold; cell.fill = cinza
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = min(70, max(12, max(len(str(x.value or "")) for x in col) + 2))
wb.save(saida)
print("ok", len(linhas), "linhas de classificação")

