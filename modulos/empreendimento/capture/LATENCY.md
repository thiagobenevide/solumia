# Medição de latência celular → PC

Ferramenta: `infra/scripts/capture_latency` (código em `capture/latency.py`). Cada quadro carrega a hora
em que nasceu como um código visual: uma grade 5×4 com moldura branca. Quem lê o código no fim da cadeia
calcula `agora − nascimento`. Tudo roda no mesmo PC, então não há relógio a sincronizar. O método vem de
*Latency contributors in WebRTC-based remote control system* (`docs/research/phone-streaming/`): carimbar
na origem, ler em cada etapa e subtrair.

Os resultados vão para `~/agent-data/recordings/studio/latency.jsonl`, com um registro por medição.

## Cadeia e pontos de leitura

```
câmera → codificador do celular → Wi-Fi → receptor do app (5600)
   ├─ 5601  prévia do app
   └─ 5602  estúdio: ponte UDP → decodificação → mixer GL → prévia x264 → 5610
```

| Porta lida | O que entra na conta |
|---|---|
| 5601 | celular inteiro + Wi-Fi + receptor |
| 5610 | o anterior + estúdio (ponte, mixer e prévia) |

A diferença 5610 − 5601 é a parte do estúdio.

## 0. Custo da própria bancada (já medido)

`capture_latency baseline` deu **101 ms a 30 fps** (51 ms a 60 fps) em 2026-12-07. São 3 quadros de
buffer do próprio ffmpeg (codificar e ler). Esse valor deve ser descontado das medições com `send`.
Nas medições com o celular, só o lado da leitura entra na conta (cerca de 1 a 2 quadros).

## 1. Só o PC (sem celular)

1. Inicie o estúdio sozinho, sem o app: `cd modulos/empreendimento/capture && python3 -m capture`.
2. Crie uma fonte de celular numa cena que ocupe a tela toda:
   ```
   curl -s -X POST localhost:5620/sources -d '{"kind":"phone","name":"Phone","config":{}}'
   curl -s -X POST localhost:5620/scenes/template -d '{"template":"cam_only","name":"latency"}'
   ```
   Se existir webcam, confira no app que a cena usa a fonte "Phone".
3. Num terminal, rode `infra/scripts/capture_latency send` (faz o papel do celular, na porta 5602).
4. Em outro terminal, rode `infra/scripts/capture_latency measure --port 5610 --label "estúdio, sem celular"`.

Resultado: o valor medido menos 101 ms é o atraso do estúdio.

Para simular um Wi-Fi ruim, use o comando abaixo. Ele afeta todo o tráfego local enquanto estiver ativo:
```
sudo tc qdisc add dev lo root netem delay 20ms 10ms loss 1%   # liga
sudo tc qdisc del dev lo root                                   # desliga
```

## 2. Com o celular (atraso real, da câmera à tela)

1. Rode `infra/scripts/capture_latency screen`: abre o código em tela cheia (Esc fecha).
2. Abra a câmera no app e conecte ao PC como sempre (receptor e estúdio ligados, mesma cena `latency`).
3. Aponte a câmera traseira para o monitor, **com o celular na horizontal**. O código inteiro, com a
   moldura branca, deve ficar no quadro. As bordas da imagem devem ficar escuras: sem janela clara nem
   lâmpada aparecendo.
4. Meça os dois pontos, 20 s cada:
   ```
   infra/scripts/capture_latency measure --port 5601 --label "celular → receptor, Wi-Fi"
   infra/scripts/capture_latency measure --port 5610 --label "celular → estúdio, Wi-Fi"
   ```
   Durante a leitura, a prévia do app nessa porta congela, porque a bancada pega os pacotes. Ela volta
   quando a medição acaba.
5. Repita com o celular no cabo USB, se o app permitir, e com o Wi-Fi em 5 GHz × 2,4 GHz. Use um
   `--label` diferente em cada medição.

Se aparecer "no code read", a imagem não mostra o código inteiro, ou há algo claro em volta, ou o
celular está na vertical.

## O que fazer com os números

- Mediana alta e estável: é buffer. Confira B-frames e GOP no codificador do celular, `probesize` e
  `analyzeduration` do receptor (`app/lib/src/recording/protocol.dart`) e a fila da ponte
  (`capture/engine.py`, `phone_bridge`). Veja o Salsify em `docs/research/phone-streaming/`.
- p95 muito acima da mediana: é a rede. Faça o comparativo de Wi-Fi e cabo, e leia os artigos de
  controle de congestionamento.
- Depois de medir, ajuste `MAX_DELAY_MS` e o atraso do áudio (`delay_ms` da fonte de microfone) para o
  valor da porta 5610.
