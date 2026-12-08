# Fábrica de peças: o que a LLM local não construiu (2026-12-04) e artigos para corrigir

Fonte: `registro` da fábrica (`factory.record`), eventos de 2026-12-04. São **192 casos**:

- **140 puladas** (`inviavel`): a triagem `molds.unfeasible` (`esteira/studio/molds.py:52`) decidiu que o N1 não
  desenha a ideia. A LLM local **nem tentou**.
- **52 falharam na construção** (`descartada`): a LLM local montou o N1, mas o portão ou a visão local reprovou.

## Diagnóstico por tipo

| Motivo | Casos | Tipo | Leitura |
|---|---|---|---|
| mapa ou órbita (`planeta`, `mapa`, `órbita`) | 41 | pulada | Lacuna real (órbita, mapa) **e falso positivo**: a triagem é regex no texto, e `ranking_planetas_em_terras` (um ranking em barras) caiu só por citar "planeta". |
| curva ou onda (`onda`, `curva`, `ondas`, `linhas que sobe`) | 35 | pulada | Lacuna real: não há molde de linha/curva temporal. Pode ter falso positivo (a palavra em outro sentido). |
| 3D ou paralaxe | 18 | pulada | Lacuna real: o N1 é 2D. É o centro dos pedidos "2.5D". |
| foto ou imagem (`imagem`, `ilustra`, `fotogr`) | 20 | pulada | Lacuna real (encaixe de imagem) e possível falso positivo ("ilustra" também é verbo). |
| ícone ou desenho | 9 | pulada | Lacuna real: o N1 não tem biblioteca de ícones. |
| perspectiva (`piso`, `horizonte`, `estrada`) | 10 | pulada | Lacuna real: pedido 2.5D. |
| trajetória livre (`rota`, `caminho que`, `trajetória`) | 7 | pulada | Lacuna real: não há caminho/trajeto animado. |
| `número com unidade (%, R$, anos…)` | 37 | falhou | Falha de formato: a LLM preenche o encaixe `numero` sem a unidade ou no formato errado. É o caso típico de saída estruturada com gramática. |
| `itens do repetir cobrem uns aos outros` | 15 | falhou | Falha de layout: células menores que a forma, itens empilhados. |

### Três causas, três frentes

1. **A triagem por palavra-chave descarta ideias que o N1 desenha** (falsos positivos). Correção barata: classificar
   pela intenção e pelos encaixes da ficha (ou pelo LLM local com saída estruturada), não por regex no texto do
   conceito. Artigos: saída estruturada e decodificação com gramática (seção C).
2. **Vocabulário do N1 limitado** (curva, órbita/mapa, trajetória, perspectiva/2.5D, ícone). Correção: novos moldes
   e primitivas, ou um caminho "SVG/código livre" com reparo guiado pelo render. Artigos: gráficos vetoriais e
   animação por LLM (seções A e B).
3. **Falhas de construção** (unidade no número, sobreposição no `repetir`). Correção: gramática que obriga o formato
   do número, restrições de layout verificadas por código antes da visão, laço de reparo com o erro do portão e
   ajuste fino (LoRA) com as peças aprovadas. Artigos: layout (seção D), autocorreção (seção E), treino (seção F).

## Lista completa

### Puladas (a triagem decidiu que o N1 não desenha; a LLM nem tentou): 140


**Peças 2.5D para um canal de astronomia e ciência. Páginas de artigos c** (`1204-113229-pe-as-2-5d-para-um-canal`)

| Peça | Intenções | Motivo |
|---|---|---|
| `ranking_planetas_em_terras` | comparacao, lista, numero | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `etapas_escada_distancias` | processo, lista, conceito | pede 3D ou paralaxe ('paralaxe'), que o N1 não desenha |
| `ranking_planetas_em_terras` | comparacao, lista, numero | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `etapas_escada_distancias` | processo, lista, conceito | pede 3D ou paralaxe ('paralaxe'), que o N1 não desenha |
| `ranking_planetas_em_terras` | comparacao, lista, numero | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `etapas_escada_distancias` | processo, lista, conceito | pede 3D ou paralaxe ('paralaxe'), que o N1 não desenha |
| `ranking_planetas_em_terras` | comparacao, lista, numero | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `etapas_escada_distancias` | processo, lista, conceito | pede 3D ou paralaxe ('paralaxe'), que o N1 não desenha |
| `ranking_planetas_em_terras` | comparacao, lista, numero | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `etapas_escada_distancias` | processo, lista, conceito | pede 3D ou paralaxe ('paralaxe'), que o N1 não desenha |
| `ranking_planetas_em_terras` | comparacao, lista, numero | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `etapas_escada_distancias` | processo, lista, conceito | pede 3D ou paralaxe ('paralaxe'), que o N1 não desenha |
| `ranking_planetas_em_terras` | comparacao, lista, numero | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `etapas_escada_distancias` | processo, lista, conceito | pede 3D ou paralaxe ('paralaxe'), que o N1 não desenha |
| `ranking_planetas_em_terras` | comparacao, lista, numero | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `etapas_escada_distancias` | processo, lista, conceito | pede 3D ou paralaxe ('paralaxe'), que o N1 não desenha |
| `ranking_planetas_em_terras` | comparacao, lista, numero | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `etapas_escada_distancias` | processo, lista, conceito | pede 3D ou paralaxe ('paralaxe'), que o N1 não desenha |
| `ranking_planetas_em_terras` | comparacao, lista, numero | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `etapas_escada_distancias` | processo, lista, conceito | pede 3D ou paralaxe ('paralaxe'), que o N1 não desenha |
| `ranking_planetas_em_terras` | comparacao, lista, numero | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `etapas_escada_distancias` | processo, lista, conceito | pede 3D ou paralaxe ('paralaxe'), que o N1 não desenha |
| `ranking_planetas_em_terras` | comparacao, lista, numero | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `etapas_escada_distancias` | processo, lista, conceito | pede 3D ou paralaxe ('paralaxe'), que o N1 não desenha |
| `ranking_planetas_em_terras` | comparacao, lista, numero | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `etapas_escada_distancias` | processo, lista, conceito | pede 3D ou paralaxe ('paralaxe'), que o N1 não desenha |
| `ranking_planetas_em_terras` | comparacao, lista, numero | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `etapas_escada_distancias` | processo, lista, conceito | pede 3D ou paralaxe ('paralaxe'), que o N1 não desenha |
| `ranking_planetas_em_terras` | comparacao, lista, numero | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `etapas_escada_distancias` | processo, lista, conceito | pede 3D ou paralaxe ('paralaxe'), que o N1 não desenha |
| `ranking_planetas_em_terras` | comparacao, lista, numero | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `etapas_escada_distancias` | processo, lista, conceito | pede 3D ou paralaxe ('paralaxe'), que o N1 não desenha |
| `ranking_planetas_em_terras` | comparacao, lista, numero | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `etapas_escada_distancias` | processo, lista, conceito | pede 3D ou paralaxe ('paralaxe'), que o N1 não desenha |
| `rosca_massa_entre_planetas` | comparacao, numero | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `exoplanetas_de_um_a_seis_mil` | comparacao, numero, narrativa_passado, dado_temporal | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `etapas_formacao_sistema_planetario` | processo, lista, conceito, narrativa_passado | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `barras_exoplanetas_por_ano` | dado_temporal, numero, comparacao | pede curva ou onda ('curva'), que o N1 não desenha |
| `ranking_mais_quente_nao_e_mais_perto` | comparacao, lista | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `termo_ilusao_lunar` | conceito | pede perspectiva ('horizonte'), que o N1 não desenha |
| `frase_cor_falsa_webb` | alerta, destaque, conceito | pede foto ou imagem ('imagens'), que o N1 não desenha |
| `pergunta_lua_gigante_horizonte` | pergunta, chamada, destaque | pede perspectiva ('horizonte'), que o N1 não desenha |
| `passo_foto_da_lua` | processo | pede foto ou imagem ('fotogr'), que o N1 não desenha |
| `etapas_deteccao_por_transito` | processo, lista, conceito | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `termo_horizonte_de_eventos` | conceito | pede perspectiva ('horizonte'), que o N1 não desenha |
| `rosca_massa_dos_planetas` | comparacao, numero | pede curva ou onda ('curva'), que o N1 não desenha |
| `barras_temperatura_planetas` | comparacao, numero, lista | pede curva ou onda ('curva'), que o N1 não desenha |
| `grade_planetas_por_transito` | numero, comparacao, dado_temporal | pede mapa ou órbita ('planeta'), que o N1 não desenha |

**Peças 2.5D para vídeos de programação e desenvolvimento de software. T** (`1204-113033-pe-as-2-5d-para-v-deos-d`)

| Peça | Intenções | Motivo |
|---|---|---|
| `ranking_endpoints_degradaram` | comparacao, lista | pede trajetória livre ('rotas'), que o N1 não desenha |
| `dois_numeros_latencia_antes_depois` | comparacao, numero, narrativa_passado, dado_temporal | pede trajetória livre ('rota'), que o N1 não desenha |

**Peças 2.5D para explicar arquitetura de software. Blocos 3D representa** (`1204-113133-pe-as-2-5d-para-explicar`)

| Peça | Intenções | Motivo |
|---|---|---|
| `etapas_monolito_para_microsservicos` | processo, lista, conceito, narrativa_passado | pede trajetória livre ('caminho que'), que o N1 não desenha |

**Peças 2.5D para vídeos de engenharia de dados. Pipelines como esteiras** (`1204-113148-pe-as-2-5d-para-v-deos-d`)

| Peça | Intenções | Motivo |
|---|---|---|
| `grade_linhas_descartadas` | numero, comparacao, dado_temporal | pede curva ou onda ('onda'), que o N1 não desenha |
| `barras_consulta_com_indice` | comparacao, numero, dado_temporal, lista | pede perspectiva ('piso'), que o N1 não desenha |
| `percentual_linhas_com_problema` | numero, comparacao, dado_temporal | pede curva ou onda ('onda'), que o N1 não desenha |

**Peças 2.5D para vídeos de carreira em tecnologia. Trilha em perspectiv** (`1204-113212-pe-as-2-5d-para-v-deos-d`)

| Peça | Intenções | Motivo |
|---|---|---|
| `percentual_vagas_para_junior` | numero, comparacao, dado_temporal | pede curva ou onda ('onda'), que o N1 não desenha |
| `rosca_semana_tech_lead` | comparacao, numero | pede foto ou imagem ('imagem'), que o N1 não desenha |

**lote do banco de ideias** (`1204-061253-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `grade_olhos_verdes` | numero, comparacao | pede curva ou onda ('onda'), que o N1 não desenha |
| `termo_albedo` | conceito | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `grade_cem_eletronicos_reciclados` | numero, comparacao, dado_temporal | pede curva ou onda ('onda'), que o N1 não desenha |
| `termo_pivotar` | conceito | pede curva ou onda ('curva'), que o N1 não desenha |
| `grade_receita_de_poucos_clientes` | numero, comparacao, dado_temporal | pede curva ou onda ('onda'), que o N1 não desenha |
| `anel_efeito_holofote` | numero, destaque, comparacao | pede foto ou imagem ('ilustra'), que o N1 não desenha |
| `ranking_animais_que_mais_matam` | comparacao, lista | pede foto ou imagem ('ilustra'), que o N1 não desenha |

**lote do banco de ideias** (`1204-054952-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `geo_grade_china_india_100` | numero, comparacao, dado_temporal | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `grade_quem_paga_assinatura` | numero, comparacao, dado_temporal | pede curva ou onda ('onda'), que o N1 não desenha |
| `etapas_escada_de_distancias` | processo, lista, conceito | pede 3D ou paralaxe ('paralaxe'), que o N1 não desenha |
| `lista_tres_criterios_planeta` | lista, processo, conceito | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `dois_numeros_custo_por_quilo` | comparacao, numero, narrativa_passado, dado_temporal | pede mapa ou órbita ('órbita'), que o N1 não desenha |

**lote do banco de ideias** (`1204-052552-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `barras_dolar_fim_de_ano` | dado_temporal, comparacao, numero, lista | pede perspectiva ('piso'), que o N1 não desenha |
| `grade_imposto_na_cesta` | numero, comparacao, dado_temporal | pede curva ou onda ('onda'), que o N1 não desenha |
| `ranking_mensageiros_km_dia` | comparacao, lista | pede perspectiva ('estrada'), que o N1 não desenha |
| `anel_mongois_terra_firme` | numero, destaque, comparacao | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `numero_celulas_no_corpo` | numero, destaque | pede curva ou onda ('curva'), que o N1 não desenha |
| `grade_oceano_pouco_visto` | numero, comparacao, dado_temporal | pede mapa ou órbita ('mapa'), que o N1 não desenha |
| `pergunta_quem_riscou_africa` | pergunta, chamada, destaque | pede mapa ou órbita ('mapa'), que o N1 não desenha |
| `pergunta_decisao_truman` | pergunta, chamada, destaque | pede foto ou imagem ('imagens'), que o N1 não desenha |

**lote do banco de ideias** (`1204-050051-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `grade_vagas_pedem_ingles` | numero, comparacao, dado_temporal | pede curva ou onda ('ondas'), que o N1 não desenha |
| `linha_curva_esquecimento` | dado_temporal, narrativa_passado, numero | pede curva ou onda ('curva'), que o N1 não desenha |
| `anel_alavanca_vs_passarela` | numero, destaque, comparacao | pede foto ou imagem ('imagem'), que o N1 não desenha |
| `linha_vida_da_garrafa` | narrativa_passado, dado_temporal, processo | pede foto ou imagem ('imagem'), que o N1 não desenha |
| `dois_numeros_custo_solar` | comparacao, numero, narrativa_passado, dado_temporal | pede foto ou imagem ('imagem'), que o N1 não desenha |
| `numero_hora_de_sol` | numero, destaque | pede foto ou imagem ('imagem'), que o N1 não desenha |

**lote do banco de ideias** (`1204-043650-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `riscado_metricas_de_vaidade` | lista, alerta | pede foto ou imagem ('imagem'), que o N1 não desenha |
| `termo_token_pedaco_de_palavra` | conceito | pede ícone ou desenho ('ícone'), que o N1 não desenha |
| `etapas_ciclo_do_hype_ia` | processo, lista, conceito, narrativa_passado | pede curva ou onda ('curva'), que o N1 não desenha |
| `grade_pilotos_que_morrem` | numero, comparacao, dado_temporal | pede curva ou onda ('onda'), que o N1 não desenha |

**lote do banco de ideias** (`1204-041750-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `anel_luz_solar_em_marte` | numero, destaque, comparacao | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `corpo_sem_gravidade` | lista, processo, conceito | pede mapa ou órbita ('órbita'), que o N1 não desenha |
| `barras_luas_dos_planetas` | comparacao, numero, lista | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `etapas_cerco_castelo` | processo, lista, narrativa_passado | pede ícone ou desenho ('ícone'), que o N1 não desenha |
| `passo_ouvir_o_vizinho` | processo | pede ícone ou desenho ('ícone'), que o N1 não desenha |
| `lista_porque_mongois_venceram` | lista, processo, conceito | pede ícone ou desenho ('ícone'), que o N1 não desenha |
| `linha_bizancio_agonia` | narrativa_passado, dado_temporal, processo | pede ícone ou desenho ('ícone'), que o N1 não desenha |
| `numero_marcha_alexandre` | numero, destaque, dado_temporal | pede mapa ou órbita ('mapa'), que o N1 não desenha |

**lote do banco de ideias** (`1204-035449-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `linha_trajetoria_de_estudo` | narrativa_passado, dado_temporal, processo | pede trajetória livre ('trajetória'), que o N1 não desenha |
| `ranking_gramas_por_kwh` | comparacao, lista | pede perspectiva ('piso'), que o N1 não desenha |

**lote do banco de ideias** (`1204-033349-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `ranking_isca_assinaturas` | comparacao, lista | pede foto ou imagem ('ilustra'), que o N1 não desenha |
| `marcos_prisao_stanford` | narrativa_passado, dado_temporal, processo | pede ícone ou desenho ('ícone'), que o N1 não desenha |
| `geo_promessa_entrega` | comparacao, numero, narrativa_passado | pede trajetória livre ('caminho que'), que o N1 não desenha |
| `grade_cem_respostas_erro` | numero, comparacao, dado_temporal | pede curva ou onda ('onda'), que o N1 não desenha |

**lote do banco de ideias** (`1204-031248-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `dois_numeros_selic_ciclo` | comparacao, numero, narrativa_passado, dado_temporal | pede perspectiva ('piso'), que o N1 não desenha |
| `dois_numeros_dia_maior_que_ano` | comparacao, numero, dado_temporal | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `chamada_olhe_para_cima` | chamada | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `termo_unidade_astronomica` | conceito | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `grade_extintas_99` | numero, comparacao, dado_temporal | pede curva ou onda ('onda'), que o N1 não desenha |

**lote do banco de ideias** (`1204-025247-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `grade_escravizados_roma` | numero, comparacao, dado_temporal | pede curva ou onda ('ondas'), que o N1 não desenha |
| `linha_do_tempo_crises_e_volta` | narrativa_passado, dado_temporal | pede foto ou imagem ('imagem'), que o N1 não desenha |
| `grade_cpf_na_bolsa` | numero, comparacao, dado_temporal | pede foto ou imagem ('imagem'), que o N1 não desenha |
| `numero_selic_hoje` | numero, destaque, dado_temporal | pede perspectiva ('piso'), que o N1 não desenha |
| `grade_terra_agua` | numero, comparacao, dado_temporal | pede curva ou onda ('onda'), que o N1 não desenha |
| `ranking_peso_orcamento` | comparacao, lista | pede curva ou onda ('curva'), que o N1 não desenha |
| `barras_mesma_taxa_tempos` | comparacao, numero, dado_temporal | pede foto ou imagem ('imagem'), que o N1 não desenha |
| `etapas_sol_vira_luz` | processo, lista, conceito | pede curva ou onda ('onda'), que o N1 não desenha |
| `grade_cem_energia_fossil` | numero, comparacao, dado_temporal | pede curva ou onda ('ondas'), que o N1 não desenha |

**lote do banco de ideias** (`1204-023047-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `frase_licao_fundador` | citacao, destaque, pergunta, chamada, alerta, conceito | pede curva ou onda ('linhas que sobe'), que o N1 não desenha |
| `marcos_ascensao_queda` | narrativa_passado, dado_temporal, processo | pede trajetória livre ('trajetória'), que o N1 não desenha |
| `fatia_mercado_cem_pontos` | numero, comparacao, dado_temporal | pede curva ou onda ('ondas'), que o N1 não desenha |
| `frase_foco_ilusao` | citacao, destaque, conceito | pede foto ou imagem ('imagem'), que o N1 não desenha |
| `grade_conformidade_asch` | numero, comparacao, dado_temporal | pede curva ou onda ('ondas'), que o N1 não desenha |
| `geo_capitulo_bloco` | capitulo, transicao | pede ícone ou desenho ('ícone'), que o N1 não desenha |
| `geo_cem_habitantes` | numero, comparacao, dado_temporal | pede curva ou onda ('ondas'), que o N1 não desenha |
| `barras_acucar_bebidas` | comparacao, numero, lista | pede foto ou imagem ('imagem'), que o N1 não desenha |
| `grade_sedentarismo` | numero, comparacao, dado_temporal | pede curva ou onda ('onda'), que o N1 não desenha |

**lote do banco de ideias** (`1204-020246-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `tulipa_salario_bulbo` | comparacao, numero, narrativa_passado, dado_temporal | pede curva ou onda ('curva'), que o N1 não desenha |
| `hiperinflacao_pao_marcos` | numero, destaque, alerta | pede curva ou onda ('curva'), que o N1 não desenha |
| `passo_ler_pib` | processo | pede curva ou onda ('onda'), que o N1 não desenha |
| `jupiter_setenta_e_um` | numero, destaque, comparacao | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `terra_menos_de_um_pixel` | citacao, destaque, pergunta, conceito | pede foto ou imagem ('imagem'), que o N1 não desenha |
| `exoplaneta_queda_de_brilho` | processo, lista, conceito | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `cabem_entre_terra_e_lua` | lista, processo, conceito | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `voyager_seis_para_vinte_cinco` | comparacao, numero, narrativa_passado, dado_temporal | pede foto ou imagem ('fotogr'), que o N1 não desenha |
| `anel_mundo_colonizado` | numero, destaque, comparacao | pede mapa ou órbita ('planeta'), que o N1 não desenha |
| `grade_camponeses_russia` | numero, comparacao, dado_temporal | pede curva ou onda ('onda'), que o N1 não desenha |
| `barras_ogivas_corrida` | dado_temporal, comparacao, numero | pede perspectiva ('piso'), que o N1 não desenha |

**lote do banco de ideias** (`1204-014146-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `grade_vendeu_no_panico` | numero, comparacao, dado_temporal | pede curva ou onda ('onda'), que o N1 não desenha |
| `chamada_serie_historia` | chamada | pede ícone ou desenho ('ícone'), que o N1 não desenha |
| `lista_carga_rota_seda` | lista, conceito | pede trajetória livre ('rota'), que o N1 não desenha |
| `riscado_erros_do_investidor` | lista, alerta | pede ícone ou desenho ('ícone'), que o N1 não desenha |
| `grade_cem_medieval` | numero, comparacao, dado_temporal | pede foto ou imagem ('imagem'), que o N1 não desenha |

**** (`1204-011155-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `grade_cada_cem` | numero, comparacao, dado_temporal | pede curva ou onda ('onda'), que o N1 não desenha |

### Falharam na construção (a LLM tentou e o portão/visão reprovou): 52


**Peças 2.5D para vídeos de programação e desenvolvimento de software. T** (`1204-113033-pe-as-2-5d-para-v-deos-d`)

| Peça | Intenções | Motivo |
|---|---|---|
| `numero_chave_vazada_minutos` |  | numero: número com unidade (%, R$, anos…) |
| `anel_cobertura_testes` |  | escura 16:9: itens do `repetir` ['Fatia'] cobrem uns aos outros (células menores que a forma): reduza o `d`/`w` do item, use menos colunas no 9:16 (`vertical`) ou dê mais espaço à caixa do repetir; escura 9:16: itens do  |

**Peças 2.5D para explicar arquitetura de software. Blocos 3D representa** (`1204-113133-pe-as-2-5d-para-explicar`)

| Peça | Intenções | Motivo |
|---|---|---|
| `anel_pool_conexoes` |  | escura 16:9: itens do `repetir` ['Fatia'] cobrem uns aos outros (células menores que a forma): reduza o `d`/`w` do item, use menos colunas no 9:16 (`vertical`) ou dê mais espaço à caixa do repetir; escura 9:16: itens do  |
| `percentual_pedidos_presos_erp` |  | numero: número com unidade (%, R$, anos…) |
| `anel_sucesso_integracao_erp` |  | escura 16:9: itens do `repetir` ['Fatia'] cobrem uns aos outros (células menores que a forma): reduza o `d`/`w` do item, use menos colunas no 9:16 (`vertical`) ou dê mais espaço à caixa do repetir; escura 9:16: itens do  |
| `numero_fila_acumulada` |  | numero: número com unidade (%, R$, anos…) |

**Peças 2.5D para vídeos de engenharia de dados. Pipelines como esteiras** (`1204-113148-pe-as-2-5d-para-v-deos-d`)

| Peça | Intenções | Motivo |
|---|---|---|
| `anel_pipelines_no_prazo` |  | escura 16:9: itens do `repetir` ['Fatia'] cobrem uns aos outros (células menores que a forma): reduza o `d`/`w` do item, use menos colunas no 9:16 (`vertical`) ou dê mais espaço à caixa do repetir; escura 9:16: itens do  |

**Peças 2.5D para vídeos de carreira em tecnologia. Trilha em perspectiv** (`1204-113212-pe-as-2-5d-para-v-deos-d`)

| Peça | Intenções | Motivo |
|---|---|---|
| `dois_numeros_horas_codando` |  | numero_a: número com unidade (%, R$, anos…); numero_b: número com unidade (%, R$, anos…) |
| `grade_candidaturas_sem_retorno` |  | numero: número com unidade (%, R$, anos…) |
| `dois_numeros_vaga_junior_experiencia` |  | numero_a: número com unidade (%, R$, anos…); numero_b: número com unidade (%, R$, anos…) |
| `numero_segundos_no_curriculo` |  | numero: número com unidade (%, R$, anos…) |

**Peças 2.5D para um canal de finanças pessoais. Telas de app de banco e** (`1204-113220-pe-as-2-5d-para-um-canal`)

| Peça | Intenções | Motivo |
|---|---|---|
| `grade_ir_renda_fixa` |  | numero: número com unidade (%, R$, anos…) |
| `percentual_taxa_de_poupanca` |  | numero: número com unidade (%, R$, anos…) |

**Peças 2.5D para um canal de astronomia e ciência. Páginas de artigos c** (`1204-113229-pe-as-2-5d-para-um-canal`)

| Peça | Intenções | Motivo |
|---|---|---|
| `dois_numeros_diametro_terra_sol` |  | numero_a: número com unidade (%, R$, anos…) |

**lote do banco de ideias** (`1204-063454-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `dois_numeros_rendimento_passa_aporte` |  | numero_a: número com unidade (%, R$, anos…); numero_b: número com unidade (%, R$, anos…) |
| `dois_numeros_colocou_e_virou` |  | numero_a: número com unidade (%, R$, anos…); numero_b: número com unidade (%, R$, anos…) |
| `grade_quem_guarda_todo_mes` |  | numero: número com unidade (%, R$, anos…) |
| `numero_assinaturas_esquecidas` |  | numero: número com unidade (%, R$, anos…) |

**lote do banco de ideias** (`1204-061253-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `anel_vegetacao_nativa` |  | escura 16:9: itens do `repetir` ['Fatia'] cobrem uns aos outros (células menores que a forma): reduza o `d`/`w` do item, use menos colunas no 9:16 (`vertical`) ou dê mais espaço à caixa do repetir; escura 9:16: itens do  |
| `dois_numeros_perda_no_caminho` |  | numero_a: número com unidade (%, R$, anos…); numero_b: número com unidade (%, R$, anos…) |
| `numero_floresta_por_minuto` |  | numero: número com unidade (%, R$, anos…) |
| `anel_clientes_que_voltam` |  | escura 9:16: itens do `repetir` ['Fatia'] cobrem uns aos outros (células menores que a forma): reduza o `d`/`w` do item, use menos colunas no 9:16 (`vertical`) ou dê mais espaço à caixa do repetir; escura 16:9: itens do  |

**lote do banco de ideias** (`1204-054952-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `anel_dorme_pouco` |  | escura 16:9: itens do `repetir` ['Fatia'] cobrem uns aos outros (células menores que a forma): reduza o `d`/`w` do item, use menos colunas no 9:16 (`vertical`) ou dê mais espaço à caixa do repetir; escura 9:16: itens do  |
| `anel_economia_prometida_entregue` |  | escura 16:9: itens do `repetir` ['Fatia'] cobrem uns aos outros (células menores que a forma): reduza o `d`/`w` do item, use menos colunas no 9:16 (`vertical`) ou dê mais espaço à caixa do repetir; escura 9:16: itens do  |

**lote do banco de ideias** (`1204-052552-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `dois_numeros_nucleo_atomo` |  | numero_a: número com unidade (%, R$, anos…) |
| `dois_numeros_orcado_vs_gasto` |  | numero_a: número com unidade (%, R$, anos…); numero_b: número com unidade (%, R$, anos…) |
| `numero_perda_do_colchao` |  | numero: número com unidade (%, R$, anos…) |

**lote do banco de ideias** (`1204-050051-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `anel_evasao_primeiro_ano` |  | escura 16:9: itens do `repetir` ['Fatia'] cobrem uns aos outros (células menores que a forma): reduza o `d`/`w` do item, use menos colunas no 9:16 (`vertical`) ou dê mais espaço à caixa do repetir; escura 9:16: itens do  |
| `numero_diploma_se_paga` |  | numero: número com unidade (%, R$, anos…) |
| `dois_numeros_efeito_posse` |  | numero_a: número com unidade (%, R$, anos…); numero_b: número com unidade (%, R$, anos…) |
| `grade_replicacao_psicologia` |  | numero: número com unidade (%, R$, anos…) |

**lote do banco de ideias** (`1204-043650-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `grade_falso_positivo` |  | numero: número com unidade (%, R$, anos…) |
| `dois_numeros_pulso_repouso` |  | numero_a: número com unidade (%, R$, anos…); numero_b: número com unidade (%, R$, anos…) |
| `dois_numeros_150_minutos` |  | numero_a: número com unidade (%, R$, anos…); numero_b: número com unidade (%, R$, anos…) |

**lote do banco de ideias** (`1204-035449-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `anel_reajuste_vs_inflacao` |  | escura 16:9: itens do `repetir` ['Fatia'] cobrem uns aos outros (células menores que a forma): reduza o `d`/`w` do item, use menos colunas no 9:16 (`vertical`) ou dê mais espaço à caixa do repetir; escura 9:16: itens do  |
| `anel_trabalha_na_area` |  | escura 9:16: itens do `repetir` ['Fatia'] cobrem uns aos outros (células menores que a forma): reduza o `d`/`w` do item, use menos colunas no 9:16 (`vertical`) ou dê mais espaço à caixa do repetir; escura 16:9: itens do  |

**lote do banco de ideias** (`1204-033349-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `dois_numeros_equipe_valor` |  | numero_a: número com unidade (%, R$, anos…) |
| `numero_anos_ate_lucro` |  | numero: número com unidade (%, R$, anos…) |
| `numero_espera_marshmallow` |  | numero: número com unidade (%, R$, anos…) |

**lote do banco de ideias** (`1204-031248-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `anel_dna_parentes` |  | escura 16:9: itens do `repetir` ['Fatia'] cobrem uns aos outros (células menores que a forma): reduza o `d`/`w` do item, use menos colunas no 9:16 (`vertical`) ou dê mais espaço à caixa do repetir; escura 9:16: itens do  |

**lote do banco de ideias** (`1204-025247-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `anel_alfabetizacao_medieval` |  | escura 16:9: itens do `repetir` ['Fatia'] cobrem uns aos outros (células menores que a forma): reduza o `d`/`w` do item, use menos colunas no 9:16 (`vertical`) ou dê mais espaço à caixa do repetir; escura 9:16: itens do  |
| `anel_cem_menos_idade` |  | escura 16:9: itens do `repetir` ['Fatia'] cobrem uns aos outros (células menores que a forma): reduza o `d`/`w` do item, use menos colunas no 9:16 (`vertical`) ou dê mais espaço à caixa do repetir; escura 9:16: itens do  |

**lote do banco de ideias** (`1204-023047-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `antes_agora_receita` |  | numero_a: número com unidade (%, R$, anos…) |
| `anel_acima_da_media` |  | escura 16:9: itens do `repetir` ['Fatia'] cobrem uns aos outros (células menores que a forma): reduza o `d`/`w` do item, use menos colunas no 9:16 (`vertical`) ou dê mais espaço à caixa do repetir; escura 9:16: itens do  |
| `mito_dez_mil_passos` |  | numero: número com unidade (%, R$, anos…) |

**lote do banco de ideias** (`1204-020246-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `luz_sol_oito_minutos` |  | numero: número com unidade (%, R$, anos…) |
| `marcos_pao_weimar` |  | numero_a: número com unidade (%, R$, anos…) |
| `esperado_natal_1914` |  | numero_a: número com unidade (%, R$, anos…); numero_b: número com unidade (%, R$, anos…) |

**lote do banco de ideias** (`1204-014146-lote-do-banco-de-ideias`)

| Peça | Intenções | Motivo |
|---|---|---|
| `dois_numeros_roma_encolhe` |  | numero_a: número com unidade (%, R$, anos…); numero_b: número com unidade (%, R$, anos…) |
| `duracao_imperio_anos` |  | numero: número com unidade (%, R$, anos…) |
| `poder_compra_regua` |  | numero: número com unidade (%, R$, anos…) |
| `imperios_alcance_dois` |  | numero_a: número com unidade (%, R$, anos…); numero_b: número com unidade (%, R$, anos…) |


## Artigos científicos (48)

IDs do arXiv; os marcados com ✓ foram conferidos por busca em 2026-12-04, os demais são referências clássicas da área
(conferir o link antes de citar).

### A. Gráficos vetoriais (SVG/TikZ) gerados por LLM — ampliar o que o executor desenha (curva, ícone, órbita, mapa)

1. Rodriguez et al. *StarVector: Generating Scalable Vector Graphics Code from Images and Text.* CVPR 2025. arXiv:2312.11556
2. ✓ Xing et al. *Empowering LLMs to Understand and Generate Complex Vector Graphics (LLM4SVG).* CVPR 2025. arXiv:2412.11102
3. ✓ Wu, Su, Liao. *Chat2SVG: Vector Graphics Generation with LLMs and Image Diffusion Models.* CVPR 2025. arXiv:2411.16602 — LLM monta um molde SVG com primitivas e depois refina.
4. ✓ Yang et al. *OmniSVG: A Unified Scalable Vector Graphics Generation Model.* 2025. arXiv:2504.06263
5. ✓ Rodriguez et al. *Rendering-Aware Reinforcement Learning for Vector Graphics Generation (RLRF).* NeurIPS 2025. arXiv:2505.20793 — recompensa vinda do render; direto para o portão + visão da fábrica.
6. ✓ Qiu et al. *Can Large Language Models Understand Symbolic Graphics Programs? (SGP-Bench).* ICLR 2025. arXiv:2408.08313 — ajuste por instruções sobre programas gráficos.
7. ✓ Polaczek et al. *NeuralSVG: An Implicit Representation for Text-to-Vector Generation.* ICCV 2025. arXiv:2501.03992
8. Wu et al. *IconShop: Text-Guided Vector Icon Synthesis with Autoregressive Transformers.* SIGGRAPH Asia 2023. arXiv:2304.14400 — ícones.
9. Carlier et al. *DeepSVG: A Hierarchical Generative Network for Vector Graphics Animation.* NeurIPS 2020. arXiv:2007.11301
10. Jain, Xie, Abbeel. *VectorFusion: Text-to-SVG by Abstracting Pixel-Based Diffusion Models.* CVPR 2023. arXiv:2211.11319
11. Xing et al. *SVGDreamer: Text Guided SVG Generation with Diffusion Model.* CVPR 2024. arXiv:2312.16476
12. Frans, Soros, Witkowski. *CLIPDraw: Exploring Text-to-Drawing Synthesis through Language-Image Encoders.* NeurIPS 2022. arXiv:2106.14843
13. ✓ Belouadi, Lukasik, Eger. *AutomaTikZ: Text-Guided Synthesis of Scientific Vector Graphics with TikZ.* ICLR 2024. arXiv:2310.00367
14. ✓ Belouadi, Ponzetto, Eger. *DeTikZify: Synthesizing Graphics Programs for Scientific Figures and Sketches with TikZ.* NeurIPS 2024. arXiv:2405.15306 — refino por MCTS sem treino extra.
15. ✓ Belouadi et al. *TikZero: Zero-Shot Text-Guided Graphics Program Synthesis.* 2025. arXiv:2503.11509
16. ✓ Vinker et al. *SketchAgent: Language-Driven Sequential Sketch Generation.* CVPR 2025. arXiv:2411.17673 — linguagem de desenho ensinada em contexto, sem treino.

### B. Animação e motion graphics gerados por código — o caso da fábrica (conceito → código de animação)

17. ✓ Liu et al. *LogoMotion: Visually-Grounded Code Synthesis for Creating and Editing Animation.* CHI 2025. arXiv:2405.07065 — gera e **repara** o código olhando o render.
18. ✓ Tseng, Cheng, Nichols. *Keyframer: Empowering Animation Design using Large Language Models.* 2024. arXiv:2402.06071
19. ✓ Ku et al. *TheoremExplainAgent: Towards Video-based Multimodal Explanations for LLM Theorem Understanding.* ACL 2025. arXiv:2502.19400 — planejador + agente de código Manim; relata problemas de layout.
20. ✓ *ManiBench: A Benchmark for Testing Visual-Logic Drift and Syntactic Hallucinations in Manim Code Generation.* 2026. arXiv:2603.13251
21. ✓ *Manimator: Transforming Research Papers into Visual Explanations (Manim).* 2025. arXiv:2507.14306
22. ✓ *MMMC: benchmark de código Manim de tutoriais profissionais.* 2025. arXiv:2510.01174
23. ✓ *LottieBench / corpus de animações Lottie.* 2026. arXiv:2604.11792 — animação vetorial, formato próximo do EffectCraft.
24. ✓ *Graphic-Design-Bench: A Comprehensive Benchmark for Evaluating AI on Graphic Design Tasks.* 2026. arXiv:2604.04192

### C. Saída estruturada e gramática — número com unidade e triagem sem regex

25. Willard, Louf. *Efficient Guided Generation for Large Language Models (Outlines).* 2023. arXiv:2307.09702
26. Geng et al. *Grammar-Constrained Decoding for Structured NLP Tasks without Finetuning.* EMNLP 2023. arXiv:2305.13971 — base da gramática GBNF do llama.cpp que a esteira já usa.
27. ✓ Dong et al. *XGrammar: Flexible and Efficient Structured Generation Engine for LLMs.* MLSys 2025. arXiv:2411.15100
28. ✓ Geng et al. *JSONSchemaBench: A Rigorous Benchmark of Structured Outputs for Language Models.* 2025. arXiv:2501.10868 — compara llama.cpp, Outlines, XGrammar.
29. Tam et al. *Let Me Speak Freely? A Study on the Impact of Format Restrictions on LLM Performance.* 2024. arXiv:2408.02442 — formato rígido pode piorar o raciocínio: pensar livre, depois preencher com gramática.
30. Poesia et al. *Synchromesh: Reliable Code Generation from Pre-trained Language Models.* ICLR 2022. arXiv:2201.11227 — restrições semânticas na decodificação.
31. Scholak et al. *PICARD: Parsing Incrementally for Constrained Auto-Regressive Decoding.* EMNLP 2021. arXiv:2109.05093

### D. Layout e design gráfico — itens do `repetir` se sobrepondo, área segura

32. Feng et al. *LayoutGPT: Compositional Visual Planning and Generation with LLMs.* NeurIPS 2023. arXiv:2305.15393
33. Lin et al. *LayoutPrompter: Awaken the Design Ability of Large Language Models.* NeurIPS 2023. arXiv:2311.06495
34. Gupta et al. *LayoutTransformer: Layout Generation and Completion with Self-attention.* ICCV 2021. arXiv:2006.14615
35. Inoue et al. *LayoutDM: Discrete Diffusion Model for Controllable Layout Generation.* CVPR 2023. arXiv:2303.08137
36. Kikuchi et al. *Constrained Graphic Layout Generation via Latent Optimization.* ACM MM 2021. arXiv:2108.00871 — restrições de não sobreposição e alinhamento.
37. Seol et al. *PosterLlama: Bridging Design Ability of Language Model to Content-Aware Layout Generation.* ECCV 2024. arXiv:2404.00995
38. ✓ Cheng et al. *Graphic Design with Large Multimodal Model (Graphist).* AAAI 2025. arXiv:2404.14368
39. ✓ Jia et al. *COLE: A Hierarchical Generation Framework for Multi-Layered and Editable Graphic Design.* 2023. arXiv:2311.16974 — tarefa dividida em subtarefas especializadas (como Claude-ideia → LLM-local).
40. Lian et al. *LLM-grounded Diffusion: layout planejado pelo LLM.* TMLR 2024. arXiv:2305.13655

### E. Autocorreção com retorno do render — laço portão/visão → reparo

41. Madaan et al. *Self-Refine: Iterative Refinement with Self-Feedback.* NeurIPS 2023. arXiv:2303.17651
42. Shinn et al. *Reflexion: Language Agents with Verbal Reinforcement Learning.* NeurIPS 2023. arXiv:2303.11366
43. Chen et al. *Teaching Large Language Models to Self-Debug.* ICLR 2024. arXiv:2304.05128
44. ✓ Yang et al. *MatPlotAgent: Method and Evaluation for LLM-Based Agentic Scientific Data Visualization.* 2024. arXiv:2402.11453 — retorno visual corrige o código do gráfico.
45. ✓ Yang et al. *ChartMimic: Evaluating LMM's Cross-Modal Reasoning via Chart-to-Code Generation.* ICLR 2025. arXiv:2406.09961
46. ✓ Hu et al. *Visual Sketchpad: Sketching as a Visual Chain of Thought for Multimodal LMs.* NeurIPS 2024. arXiv:2406.09403

### F. Treino da LLM local com o que deu certo (LoRA com as peças aprovadas)

47. Hu et al. *LoRA: Low-Rank Adaptation of Large Language Models.* ICLR 2022. arXiv:2106.09685
48. Zelikman et al. *STaR: Bootstrapping Reasoning With Reasoning.* NeurIPS 2022. arXiv:2203.14465 — treinar só com as tentativas que passaram no portão.

## Próximos passos sugeridos (sem implementar)

1. Trocar a triagem por regex (`molds.unfeasible`) por classificação pela ficha + LLM com gramática (C): recupera os
   falsos positivos sem tocar no N1.
2. Gramática GBNF obrigando `numero` com unidade (C): ataca 37 falhas.
3. Checagem geométrica do `repetir` antes da visão e reparo com o erro (D, E): ataca 15 falhas.
4. Novos moldes: linha/curva temporal, órbita/anel, trajeto em caminho, ícones de biblioteca (A, B).
5. 2.5D: molde com transformação de perspectiva fixa (camadas + `skew`/`rotateX` em parâmetros) antes de deixar a LLM
   inventar perspectiva livre (A, B).
6. LoRA com as peças aprovadas e as reprovadas como contraexemplo (F), via `./dark dataset train`.

---

## Parte 2 — Artigos próximos da nossa realidade (modelo local ≤ 14B, quantizado, GPU de 16 GB, Claude só para escalar)

Mesma convenção: ✓ = conferido por busca em 2026-12-04; sem marca = referência conhecida, conferir o link. A busca
por "destilação professor grande → modelo local" e por "gráficos/visualização com modelo pequeno" não chegou a rodar
(limite de busca); os itens de destilação abaixo são referências conhecidas, não conferidas.

### G. Modelos de ~7B gerando gráficos vetoriais, treinados com o retorno do render (o caso da fábrica em escala local)

49. ✓ *Symbolic Graphics Programming with Large Language Models.* 2025. arXiv:2509.05208 — RL com recompensa verificável no Qwen-2.5-7B; os autores relatam qualidade de SVG no nível dos sistemas de ponta.
50. ✓ *Reason-SVG: Enhancing Structured Reasoning for Vector Graphics Generation with Reinforcement Learning.* 2025. arXiv:2505.24499 — Qwen2.5-VL-7B escreve a justificativa de design antes do código (parecido com conceito → N1).
51. ✓ *IntroSVG: Learning from Rendering Feedback for Text-to-SVG Generation via an Introspective Generator-Critic Framework.* CVPR 2026. arXiv:2603.09312 — gerador e crítico no mesmo 7B, pesos públicos (Apache 2.0); equivale a juntar a LLM local e a visão local.
52. ✓ *RefineSVG: Visual Feedback-Driven Reinforcement Learning for Image-to-SVG Generation.* 2026. arXiv:2607.27699 — variantes 3B e 7B.
53. ✓ *GVR-Coder: A Visual-Feedback Framework for Structured SVG Generation in Complex Document and Meeting Scenarios.* 2026. arXiv:2607.28073
54. ✓ *RoboSVG: A Unified Framework for Interactive SVG Generation with Multi-modal Guidance.* 2025. arXiv:2510.22684
55. ✓ *Compositional SVG Generation via VLM-Driven Hierarchical Semantic Parsing.* 2026. arXiv:2609.14657
56. ✓ *SVGenius: Benchmarking LLMs in SVG Understanding, Editing and Generation.* 2025. arXiv:2506.03139 — modelos abertos ficam atrás e todos pioram com a complexidade (por isso os moldes simples funcionam e os livres não).

### H. Modelos pequenos e saída estruturada (JSON/gramática) — o N1 e o "número com unidade"

57. ✓ *When Correct Isn't Usable: Improving Structured Output Reliability in Small Language Models.* 2026. arXiv:2605.02363 — modelos de 7–9B; erros pequenos de formato (escape inválido) zeram a saída; mudar a instrução levou de 8,5% para 39%.
58. ✓ *Constrained Decoding Eliminates Structural Failures in Small LLMs but Reveals a Scale-Dependent Semantic Gap.* 2026. arXiv:2609.23742 — a gramática resolve a estrutura, mas o valor pode continuar errado (nosso caso: o JSON passa e o número sai sem unidade).
59. ✓ *The Structured Output Benchmark.* 2026. arXiv:2604.25359 — distância de 15 a 25 pontos entre "JSON válido" e "valor correto".
60. ✓ *StructuredRAG: JSON Response Formatting with Large Language Models.* 2024. arXiv:2408.11061 — Llama 3 8B em 4 bits; listas e objetos compostos são os mais difíceis (como o `repetir`).
61. ✓ *Performance Trade-Offs of Optimizing Small Language Models for E-Commerce.* MDPI Big Data and Cognitive Computing 10(5):155, 2026 — Llama 3.2 1B com ajuste fino eficiente chega a 98,8% numa tarefa estruturada estreita; GGUF 4 bits quase não perde (0,984).

### I. Quantização (GGUF/4 bits) e geração de código — o que se perde rodando na 5060 Ti

62. ✓ *Evaluating Quantized Large Language Models for Code Generation on Low-Resource Language Benchmarks.* 2024. arXiv:2410.14766 — GGUF 2/4/8 bits; 7B em 4 bits supera 3B em meia precisão; linguagem pouco vista (como o N1) fica abaixo de 50%.
63. ✓ *Quantize with Confidence? An Empirical Study of Quantization for Code Generation.* 2026. arXiv:2607.14181 — compara GPTQ, AWQ, QuIP#, AQLM, BitsAndBytes e GGUF Q4_K_M em Qwen2.5-Coder-7B; 4 bits em geral preserva o código.
64. ✓ *Precision or Peril: A PoC of Python Code Quality from Quantized LLMs.* 2024. arXiv:2411.10656 — contraponto: 4 bits pode degradar a qualidade; 8 bits é mais estável.
65. ✓ *How Quantization Impacts Privacy Risk on LLMs for Code?* 2025. arXiv:2508.00128 — mede ~3% de queda em 4 bits, maior nos modelos menores.
66. ✓ *Optimizing LLMs Using Quantization for Mobile Execution.* 2025. arXiv:2512.06490
67. Frantar et al. *GPTQ: Accurate Post-Training Quantization for Generative Pre-trained Transformers.* ICLR 2023. arXiv:2210.17323
68. Lin et al. *AWQ: Activation-aware Weight Quantization for LLM Compression and Acceleration.* MLSys 2024. arXiv:2306.00978

### J. Local primeiro, nuvem para escalar (a divisão LLM local × Claude da esteira)

69. ✓ *Do I Need the Cloud? Uncertainty-Aware Step-Level Handoff for Small Language Model Agents.* 2026. arXiv:2610.07816 — o mais próximo do nosso "socorro do Claude": decidir antes de executar quando passar para o modelo forte.
70. ✓ *Evaluating Escalation Signals for LLM Routing: Targets, Controls, and Five Ways to Fool Yourself.* 2026. arXiv:2610.07354 — contas de quando escalar compensa (o modelo grande precisa custar ~23× o pequeno).
71. ✓ *Cluster, Route, Escalate: Cascaded Framework for Cost-Aware LLM Serving.* 2026. arXiv:2606.27457 — servidor local, escala só as saídas fracas.
72. ✓ *Signed Rescue Routing: Harm-Aware Cascades for Efficient LLM Inference.* 2026. arXiv:2609.07786
73. ✓ *HybridServe: Efficient Serving of Large AI Models with Confidence-Based Cascade Routing.* 2025. arXiv:2505.12566
74. ✓ *Dynamic Model Routing and Cascading for Efficient LLM Inference: A Survey.* 2026. arXiv:2603.04445
75. ✓ *Towards Efficient Multi-LLM Inference: Characterization and Analysis of LLM Routing and Hierarchical Techniques.* 2025. arXiv:2506.06579
76. Chen, Zaharia, Zou. *FrugalGPT: How to Use Large Language Models While Reducing Cost and Improving Performance.* 2023. arXiv:2305.05176
77. Ding et al. *Hybrid LLM: Cost-Efficient and Quality-Aware Query Routing.* ICLR 2024. arXiv:2404.14618
78. Ong et al. *RouteLLM: Learning to Route LLMs with Preference Data.* 2024. arXiv:2406.18665
79. Aggarwal et al. *AutoMix: Automatically Mixing Language Models.* NeurIPS 2024. arXiv:2310.12963

### K. Destilação e ajuste fino barato — o Claude cria, a LLM local aprende (LoRA ≤ 12B do `dataset train`)

80. Dettmers et al. *QLoRA: Efficient Finetuning of Quantized LLMs.* NeurIPS 2023. arXiv:2305.14314 — ajuste fino em 4 bits que cabe numa GPU de 16 GB para modelos de ~7–13B.
81. Hsieh et al. *Distilling Step-by-Step! Outperforming Larger Language Models with Less Training Data and Smaller Model Sizes.* ACL Findings 2023. arXiv:2305.02301 — usar a justificativa do professor (o conceito do Claude) como sinal de treino.
82. Wang et al. *Self-Instruct: Aligning Language Models with Self-Generated Instructions.* ACL 2023. arXiv:2212.10560
83. Wei et al. *Magicoder: Empowering Code Generation with OSS-Instruct.* ICML 2024. arXiv:2312.02120 — 7B treinado com dados sintéticos gerados por modelo grande.
84. Luo et al. *WizardCoder: Empowering Code LLMs with Evol-Instruct.* ICLR 2024. arXiv:2306.08568
85. Gunasekar et al. *Textbooks Are All You Need (phi-1).* 2023. arXiv:2306.11644 — modelo pequeno com dados poucos e de alta qualidade.
86. Zhou et al. *LIMA: Less Is More for Alignment.* NeurIPS 2023. arXiv:2305.11206 — ~1.000 exemplos bons bastam (as peças aprovadas da fábrica).
87. Rafailov et al. *Direct Preference Optimization (DPO).* NeurIPS 2023. arXiv:2305.18290 — aprovadas × reprovadas na revisão viram pares de preferência.
88. Hui et al. *Qwen2.5-Coder Technical Report.* 2024. arXiv:2409.12186 — modelo-base de código usado em vários dos estudos acima.
89. Gemma Team. *Gemma 3 Technical Report.* 2025. arXiv:2503.19786 — família do `gemma` de 12B que a esteira usa.

### O que esses trabalhos dizem sobre a nossa situação

- **7B na GPU local dá conta de gráficos estruturados** quando é treinado com o retorno do render (G). O ganho vem
  do laço "renderiza → mede → ajusta", que a fábrica já tem (portão + visão), não do tamanho do modelo. Usar as
  aprovadas e reprovadas como dados de treino é o passo que falta (K: QLoRA + DPO).
- **Gramática resolve a estrutura, não o valor** (H). Para o "número com unidade", além da GBNF vale validar o
  valor por código e devolver o erro ao modelo.
- **4 bits é aceitável; a linguagem própria (N1) é o ponto fraco** (I). Exemplos de N1 no prompt e LoRA pesam mais que
  subir a precisão.
- **Escalar para o Claude só compensa com bom sinal de incerteza** (J). Para não gastar o Claude, a triagem e o socorro
  devem decidir pela ficha e pelo erro do portão, não por palavra solta.
