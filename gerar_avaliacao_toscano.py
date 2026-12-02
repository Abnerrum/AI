import sys
from docx import Document
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH

saida = sys.argv[1]
d = Document()
st = d.styles["Normal"]
st.font.name = "Calibri"
st.font.size = Pt(11)


def titulo(txt, nivel=1):
    h = d.add_heading(txt, level=nivel)
    for r in h.runs:
        r.font.color.rgb = RGBColor(0x1F, 0x38, 0x64)


def par(txt, negrito=False, italico=False):
    p = d.add_paragraph()
    r = p.add_run(txt)
    r.bold = negrito
    r.italic = italico
    return p


def itens(lista, estilo="List Bullet"):
    for t in lista:
        d.add_paragraph(t, style=estilo)


def tabela(linhas, cab):
    t = d.add_table(rows=1, cols=len(cab))
    t.style = "Light Grid Accent 1"
    for i, c in enumerate(cab):
        t.rows[0].cells[i].text = c
        for r in t.rows[0].cells[i].paragraphs[0].runs:
            r.bold = True
    for l in linhas:
        cels = t.add_row().cells
        for i, v in enumerate(l):
            cels[i].text = v


p = d.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("AVALIAÇÃO DE CONTESTAÇÃO — PROCESSO 5814222-72.2026.8.09.0079")
r.bold = True
r.font.size = Pt(15)
p = d.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.add_run("Marcos Vinicius Toscano Araujo x Núcleo Service e Samsung — JEC de Itaberaí\n"
          "Análise de uso interno, elaborada em 28/10/2026 — documento de apoio, não é peça processual").italic = True

titulo("1. Identificação")
itens([
    "Ação de repetição de indébito c/c indenização por danos morais, no Juizado Especial Cível de Itaberaí-GO.",
    "Autor: Marcos Vinicius Toscano Araujo (adv. Mariana Aparecida de Carvalho Oliveira, OAB/GO 51.585).",
    "Réus: Núcleo Service Comércio e Serviços em Telecomunicações Ltda e Samsung.",
    "Pedidos: devolução em dobro de R$ 385,00 (R$ 770,00), danos morais sugeridos em R$ 10.000,00 e inversão do ônus da prova. Valor da causa: R$ 10.385,00.",
    "Audiência de conciliação em 16/10/2026: sem acordo. Núcleo presente (preposta e advogado); Samsung ausente.",
    "Contestação da Núcleo datada de 28/10/2026 (Advs. Johnny K Almeida de Moraes, OAB/GO 41.255, e Matheus Ataides de Oliveira, OAB/GO 63.986).",
    "Processo anterior sobre os mesmos fatos: 5399756-41.2026.8.09.0079, extinto sem mérito em 07/08/2026 por ausência do autor (art. 51, I, Lei 9.099/95), com condenação do autor às custas (art. 51, §2º).",
])

titulo("2. Resumo do caso")
par("O autor comprou um celular em 08/08/2025. Levou-o à assistência por defeito na tela. A nota de pagamento anexa à inicial mostra:")
tabela([
    ["GH81-26440A — Display", "R$ 380,00", "R$ 380,00", "R$ 0,00"],
    ["GH81-26447A — Bateria", "R$ 255,00", "R$ 255,00", "R$ 0,00"],
    ["GH81-26450A — PCI-SUB", "R$ 345,00", "R$ 0,00", "R$ 345,00"],
    ["GH81-26528A — Cola da tampa", "R$ 40,00", "R$ 0,00", "R$ 40,00"],
    ["Total cobrado do autor", "", "", "R$ 385,00"],
], ["Item", "Valor", "Desconto", "Subtotal"])
par("")
par("Tese do autor: o defeito é de fabricação, estava no prazo de garantia e a cobrança do conector (PCI-SUB) e da cola é abusiva. "
    "A inicial não menciona oxidação, laudo ou orçamento, e não nega que tenha sido informado e pago.")
par("Tese da Núcleo: o laudo técnico (29/06/2026, técnico Jeová Machado Pereira) constatou contato com líquido e uso em desacordo com o Manual e o Termo de Garantia. "
    "O orçamento foi apresentado e autorizado. O defeito coberto (display e bateria) foi atendido sem custo, e só a PCI-SUB e a cola foram cobradas.")

titulo("3. Pontos fortes da contestação")
itens([
    "Laudo técnico anexado, com foto da oxidação e conclusão objetiva.",
    "A nota confirma a cobertura em garantia de display e bateria, o que afasta a tese de recusa da garantia.",
    "A inicial reconhece que o autor foi informado da cobrança e a pagou; não impugna o laudo nem apresenta laudo próprio.",
    "Dano moral sem qualquer prova na inicial (apenas 'transtornos, frustração e abalo').",
    "Tom profissional e boa organização por tópicos.",
])

titulo("4. Pontos de risco e correções recomendadas")
par("Em ordem de importância:", negrito=True)
riscos = [
    ("Cola (R$ 40,00)",
     "É o ponto mais fraco. A inicial diz que a cola serviu para fixar a tela, que foi trocada em garantia. A nota diz 'cola da tampa'. "
     "Se o juiz entender que a cola é insumo da troca de display coberta pela garantia, há risco de condenação em R$ 40,00 (R$ 80,00 em dobro). "
     "Avaliar devolver esse valor ou provar tecnicamente que a cola foi necessária para o reparo da PCI."),
    ("Contradição do laudo",
     "O laudo diz que o produto está 'excluído da garantia', mas display e bateria foram cobertos (R$ 635,00). O autor pode usar isso para sustentar cortesia ou que a exclusão não era total. "
     "A peça deve explicar o critério: exclusão apenas dos componentes atingidos pela oxidação."),
    ("Prova da autorização do orçamento",
     "A peça afirma que o autor aprovou expressamente o orçamento, mas só o laudo aparece anexado. Juntar o orçamento, o registro da aprovação (COS/GSPN, mensagem ou assinatura) e o comprovante de pagamento."),
    ("Uso da nota na contestação",
     "A peça não cita os R$ 635,00 concedidos em garantia contra os R$ 385,00 cobrados. Incluir esse comparativo reforça a boa-fé."),
    ("Repetição em dobro",
     "A ementa citada exige má-fé do credor, entendimento superado. O STJ (EAREsp 676.608/RS, 2021) exige apenas conduta contrária à boa-fé objetiva. Conferir e atualizar a fundamentação."),
    ("Dano moral",
     "Falta citar o Verbete nº 24 do TJGO (inadimplemento contratual não configura dano moral in re ipsa) e precedente sobre desvio produtivo. Os acórdãos citados (ofensas recíprocas, TJ-RS) não se relacionam bem ao caso."),
    ("Jurisprudência com erros",
     "A peça atribui ao STJ um entendimento, mas cita Turma Recursal do TJGO. Há caracteres corrompidos (&Iacute;, &gt;, '?culpa?'). "
     "Os precedentes de fruição de imóvel (coisa julgada) e busca e apreensão (ônus da prova) são pouco pertinentes."),
    ("Resíduos de modelo",
     "'Rés' e 'requerentes' no plural, 'família do autor', 'prova negativa pela requerida' sem sentido, 'htpps' no rodapé, 'momento atendimento'. Revisar a redação."),
    ("Pedido de custas e honorários",
     "O pedido (h) de condenação em custas e honorários normalmente não cabe no JEC de 1º grau (art. 55, Lei 9.099/95), salvo litigância de má-fé. Remover ou ajustar."),
    ("Preliminar de incompetência por perícia",
     "Frágil, porque o laudo já é prova técnica e as Turmas Recursais raramente acolhem a tese. Sugestão: pedido principal de julgamento antecipado e perícia apenas como pedido subsidiário, dentro do JEC."),
    ("Processo anterior",
     "A peça o usa apenas como argumento. A sentença condenou o autor às custas; vale pedir a comprovação do pagamento e verificar no FONAJE se isso condiciona a nova ação. "
     "A ementa sobre coisa julgada que a peça cita não se aplica a extinção sem mérito."),
    ("Samsung ausente e redação em nome das 'rés'",
     "A contestação é só da Núcleo, mas fala em nome das 'rés' e atribui à Samsung a troca do display e da bateria. Alinhar a redação. A ausência da Samsung gera risco de revelia só para ela, mas pode pesar na solidariedade."),
    ("Prazo",
     "Confirmar no PROJUDI o prazo de contestação fixado após a audiência; a ata não o informa."),
]
for t, txt in riscos:
    p = d.add_paragraph(style="List Number")
    p.add_run(t + ". ").bold = True
    p.add_run(txt)

titulo("5. Exposição financeira (estimativa)")
tabela([
    ["Restituição simples", "R$ 385,00"],
    ["Restituição em dobro (pedido)", "R$ 770,00"],
    ["Dano moral sugerido pelo autor", "R$ 10.000,00"],
    ["Risco mais provável se perder na cola", "R$ 40,00 a R$ 80,00"],
], ["Cenário", "Valor"])
par("")
par("O dano moral é o maior valor do pedido, mas a inicial não traz prova de abalo. A estimativa de condenação provável depende do juízo, e não pode ser garantida.", italico=True)

titulo("6. Providências sugeridas")
itens([
    "Reunir e juntar: orçamento aprovado, registro da aprovação, comprovante de pagamento, OS completa e laudo na íntegra.",
    "Verificar o modelo do aparelho e o argumento de resistência à água (classificação IP), que o autor pode usar.",
    "Decidir com o advogado se vale devolver os R$ 40,00 da cola.",
    "Corrigir os pontos 4 a 9 da seção 4 antes de qualquer complemento ou protocolo.",
    "Confirmar o prazo de contestação e a situação da Samsung nos autos.",
    "Considerar proposta de acordo ancorada no valor da cola, se houver nova audiência.",
], estilo="List Number")

titulo("7. Documentos analisados")
itens([
    "Contestação (17 págs., 28/10/2026), ata de audiência (16/10/2026), petição inicial (data no texto: 27/04/2026) e sentença do processo 5399756-41.2026.8.09.0079.",
    "A data da inicial (27/04/2026) coincide com a do processo anterior; o usuário confirmou que o arquivo é o do processo correto.",
    "Não foram analisados: laudo na íntegra, orçamento, nota fiscal da compra e peças do processo anterior além da sentença.",
])
par("Documento de apoio interno. A estratégia final cabe ao advogado responsável.", italico=True)

d.save(saida)
print("ok", saida)
