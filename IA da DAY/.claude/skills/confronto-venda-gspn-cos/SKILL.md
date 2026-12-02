---
name: confronto-venda-gspn-cos
description: Roda no COS, OS por OS de uma lista, o confronto valor pago x orcamento, ajusta pecas/servicos/desconto, salva rascunho, cria a venda no GSPN e libera a OS; no fim entrega Excel com divergencias e erros. Use quando o usuario pedir confronto de valor pago, "rotina de venda GSPN", "liberar as OS da planilha" ou mandar lista/planilha de OS de venda.
---

# Confronto valor pago x orcamento + venda GSPN (COS)

## USE O ROBO (rapido, ~5 s por OS)
Lista em planilha/txt: rode `venv\Scripts\python.exe robo_confronto.py --lista <arquivo>` (Bash/PowerShell) em vez
de fazer pela tela. Ele usa o Edge/Chrome conectado (atalho "Edge - Assistente", ja logado no COS), aplica TODAS as
regras abaixo, responde alertas sozinho, grava o CSV do dia e pula OS ja concluidas. `--simular` so calcula, sem salvar.
Lista em print/foto: transcreva os numeros para anexos/AAAA-MM-DD/lista_os.txt e rode o robo com ela.
Fazer pela tela (passos abaixo) so se o robo nao conseguir conectar. O usuario tambem tem o botao
"Confronto venda GSPN > Rodar robo" no painel.
Descoberta (02/12/2026): o "ID peca" + Enter so lanca saida para venda feita no dia ("So e possivel dar saida em
pecas para vendas realizadas na data atual"); nesse caso a venda e criada direto em Criar Venda GSPN (o robo faz isso).

Esta skill e a fonte de verdade da rotina (regras fechadas com o usuario em 02/12/2026).
Se uma linha antiga do conhecimento.md disser outra coisa, vale ESTA skill.

## Autorizacao (ja dada)
- O usuario autorizou rodar a LISTA INTEIRA sem parar: salvar rascunho, criar venda GSPN e liberar
  toda OS que passar nas regras. NAO peca confirmacao por OS, NAO faca "OS de teste", NAO pare
  para perguntar no meio.
- Tudo que nao se encaixar nas regras: NAO mexe na OS, anota no CSV de resultado e vai para a proxima.
  Duvidas vao no resumo final, nunca no meio do lote.
- Login do COS e do usuario. Se cair em Entrar.jsp, pare e peca para ele entrar (unica parada permitida,
  alem do COS fora do ar).

## Entrada
- Lista de OS: planilha/print/txt anexado (ultima: anexos\2026-12-02\os_venda_contigo_88.txt, 88 OS).
  Use exatamente as OS que o usuario mandou, sem filtrar por status/atendimento por conta propria.
- Ordem crescente. Progresso em `resultado_confronto_AAAA-MM-DD.csv` (raiz do projeto, separador `;`), colunas:
  `OS;categoria;OS_fabricante;cliente;modelo;status_COS;pecas_usadas;valor_orcamento;itens_orcamento;pagamento;pago;restante;mensagem_erro;observacao`
  (`categoria` = valor da coluna CSV da tabela abaixo). Grave a linha logo apos terminar cada OS.
- Retomar: leia o CSV mais recente da mesma lista e pule as OS ja registradas, EXCETO as com categoria
  `aguarda decisao...` ou `divergencia de valor (peca + servico)`: essas foram travadas por regras que
  agora existem; refaca e substitua a linha.

## Navegador
- Use o navegador onde o COS esta logado: `assistente` -> `conectar_navegador` (Edge/Chrome do atalho
  "... - Assistente") ou Claude in Chrome. Base: http://192.168.25.131:8080/COS_CSO/app/
- Uma aba por OS; feche a aba da OS anterior (mais de 3 abas do COS deixa o COS travando).
- Atalhos: pagina da OS `ordens-de-servico/NNN`; orcamento
  `ordens-de-servico/NNN?pagina=new%2Fso%2FQuotation.jsp%3Fso%3DNNN`.
- A pagina da OS abre com a janela "Criar venda" por cima: feche no X para ler a OS.
- COS travou (print/timeout/pagina branca): feche a aba, abra de novo pela URL e tente ate 2 vezes.
  Na 3a falha anote `COS travou` e siga para a proxima OS. Nao pare o lote por isso.

## Passos por OS
1. Abrir a OS. Ler: status, Valor (valor do orcamento) e "Informacoes de pecas usadas" (codigo e ID de cada linha).
2. Abrir Orcamento. Ler Produtos, Servicos, Pagamento (com estorno?) e Totais.
3. Aplicar a tabela de decisao abaixo ate Total = Valor = Pago e Restante = 0.
4. Conferiu: Salvar rascunho (botao azul no fim da pagina).
5. `< Voltar para OS` (abre a janela Criar venda) -> digitar o ID da peca usada -> Criar Venda GSPN.
   **Varias pecas: criar a venda uma vez para CADA ID** de "Informacoes de pecas usadas"
   (reabrir a janela Criar venda e digitar o proximo ID). Anote cada ID que deu erro.
6. Descer a pagina -> Liberar.
7. Registrar no CSV e ir para a proxima OS.

## Tabela de decisao
| Situacao | O que fazer | CSV `situacao` |
|---|---|---|
| OS cancelada, entregue, ou Salvar da erro 80000 (status invalido) | nao mexer | `nao_aplicavel` |
| Sem pagamento, ou so pagamento estornado | nao mexer | `erro_pagamento` |
| Pagamento diferente do Valor do orcamento | nao mexer | `divergencia_valor` |
| Peca usada nao esta em Produtos | Produtos > Adicionar > digitar o codigo > escolher a sugestao (TODOS os codigos, com a quantidade) | (segue) |
| Codigo da peca nao existe no cadastro do COS | nao mexer | `peca_nao_cadastrada` |
| Total das pecas **menor** que o pago (inclui peca R$ 0,00) | Servicos > Adicionar > "PEL" > "PELICULA ANTI REFLEXO FOSCO"; se passar do pago, Desconto ate fechar | (segue) |
| Total das pecas **maior** que o pago | Desconto ate Total = Pago | (segue) |
| Desconto necessario > 60% do subtotal | nao salvar | `divergencia_desconto` |
| Tudo confere | passos 4 a 6 | `ok` |
| Criar venda deu erro de pagamento | nao liberar | `erro_venda_pagamento` |
| Criar venda deu outro erro (ex.: `AdicionarCodigoEstoqueGSPN`) | clicar OK no alerta, seguir e Liberar | `erro_venda` + mensagem exata e ID |
| Liberar deu erro | anotar e seguir | `erro_liberar` + mensagem |

No `detalhe` escreva o necessario para o usuario entender sem abrir a OS: valor, pago, codigos/IDs,
desconto aplicado, mensagem de erro exata.

## Fim do lote
- Gerar Excel `confronto_venda_gspn_AAAA-MM-DD.xlsx` em relatorios/operacional/ com abas:
  Resumo (totais por situacao e lista das OK), Divergencias (erro_pagamento, divergencia_*, peca_nao_cadastrada,
  nao_aplicavel), Erros venda GSPN (erro_venda*, erro_liberar, COS travou). Por OS: OS, cliente, status,
  pecas (codigo/ID), valor, pago, desconto, itens inseridos, situacao, mensagem exata, data/hora,
  se salvou rascunho e se liberou.
- Responder curto: quantas OK, quantas em cada problema, link do Excel e, so agora, as duvidas.
