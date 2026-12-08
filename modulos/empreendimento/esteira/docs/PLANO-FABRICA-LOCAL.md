# Fábrica local de peças: gerar mais, gastar menos Claude, ter dados para treinar

Diagnóstico (registro da fábrica e dataset em 2026-12-04):

- LLM local (EffectCraft/N1): 15 peças geradas × 126 descartadas × 76 inviáveis (~7% de rendimento).
- Revisão do Claude por peça: 148 revisões, **1 aprovada**, ~US$ 10,33. As reprovações eram, em sua maioria,
  defeitos geométricos mensuráveis (texto sobre texto, `{{marcador}}` literal na tela, texto fora do quadro).
- Dataset `peca_animar`: 608 registros, só 3 utilizáveis para SFT (mínimo 500), porque sem veredito humano
  nada contava, nem as versões que passaram no portão técnico.

## O que os artigos de `docs/research/` (PDFs fora do git) indicam e o que foi feito

| Ideia (artigo) | Na esteira |
|---|---|
| Verificar relações espaço-temporais por programa, não por "olhar" (MoVer; LogoMotion compara caixas do último quadro) | `_ec/fim.jsx` mede, nos instantes da prova, `sobrepoe A \| B` (textos que colidem) e `marcador A` (`{{...}}` na tela); `ec.relation_errors` vira erro do portão e volta de graça para a LLM local |
| Feedback extrínseco (render/compilador) vale mais que autocrítica; Renderer-in-the-loop (ManimAgent, ELLMPEG) | o laço de 4 rodadas com o erro do portão já existia; agora o portão pega o que antes só o Claude via |
| Percepção cara fora do laço do gerador; achados compactos (VibeVideoAgent) | revisão do Claude por peça desligada por padrão (`options.factory_claude_review`, painel → Opções); peça que passa no portão medido vai direto para a revisão da pessoa |
| Destilação com sinal de comportamento do usuário; aumento de dados nos erros do aluno (Visual Editing distillation) | veredito da pessoa = sinal de treino; versões que passaram no portão sem veredito viram `prata` |
| SFT + GRPO com recompensa de execução; o modelo aprende a consertar código (ManimTrainer) | exportação gera `prata/<tarefa>.jsonl` (verificado por execução), `reparo/<tarefa>.jsonl` (versão reprovada + erros → versão que passou) e DPO "passou × reprovou" da mesma peça |
| Atualizações esparsas num documento persistente (VAnim) | já é o modo patch (`n1/patch.py`); mantido |

Efeito imediato no dataset atual, sem gerar nada novo: `peca_animar` passou de 3 exemplos para 3 SFT +
95 prata + 15 reparo; os pares DPO foram de 161 para 421. Treino: `./dark dataset export` e depois
`./dark dataset train --app effectcraft --silver` (prata e reparo só no split de treino; a validação continua
humana; o mínimo conta SFT + prata).

## Próximos passos

1. Rodar a fábrica local com a revisão do Claude desligada e revisar no app: cada aprovação vira SFT ouro.
2. Quando SFT + prata ≥ 500: treinar o LoRA ≤12B (`gemma-4-12b`) com `--silver` e promover pela bancada `n1_*`.
   O modelo menor e treinado substitui o `gemma-4-26b-a4b` da fábrica (mais rápido, cabe com folga nos 16 GB).
3. GRPO com a recompensa do portão medido (passou/erros/estouro) sobre o LoRA SFT (ManimTrainer, VAnim).
4. Investigar "a LLM local não respondeu" (23 descartes): o rastro guarda só as últimas chamadas;
   gravar o motivo (tempo, contexto, JSON) no evento `descartada`.
5. Mais predicados medidos no `fim.jsx` (ordem das entradas, elemento que nunca aparece, peça incompleta em 2 s).
