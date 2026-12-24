# Processador de Imagens Serverless na Google Cloud

[![Python Tests](https://github.com/Wikten-Medeiros/gcp-serverless-image-processor/actions/workflows/tests.yml/badge.svg)](https://github.com/Wikten-Medeiros/gcp-serverless-image-processor/actions/workflows/tests.yml)

Ao receber uma imagem no Cloud Storage, o serviço redimensiona o arquivo, converte uma cópia para WebP e salva o resultado em um bucket privado. O original permanece intacto.

No teste com uma imagem PNG de 2,01 MB, a cópia em WebP ocupou **99,1 kB**, uma redução de **95,06%**.

![Comparação da imagem de entrada com a saída WebP na mesma escala](docs/evidencias/comparacao-imagens.png)

## Resultados do laboratório

| Indicador | Resultado observado |
| --- | ---: |
| Imagem original (PNG) | 2.006.671 bytes |
| Imagem otimizada (WebP) | 99.098 bytes |
| Redução de tamanho | **95,06%** |
| Resolução da imagem otimizada | 1200 × 900 px |
| Latência da primeira requisição | 2,646 s |
| Testes automatizados locais | 13 aprovados |
| Cenários de integração na nuvem | 6 aprovados (incluindo 1 simulação autenticada de evento duplicado) |

A redução corresponde a uma imagem de exemplo e não representa uma média de desempenho. A comparação visual das duas imagens apresentou boa preservação de qualidade na escala observada. A latência foi extraída dos logs de requisição do Cloud Run e não inclui todo o intervalo entre o upload e a entrega do evento.

## Arquitetura

![Diagrama da arquitetura do processador de imagens](docs/arquitetura-processador-imagens-gcp.drawio.svg)

1. Um usuário autenticado envia uma imagem ao bucket de entrada do Cloud Storage.
2. A finalização de uma nova geração do objeto produz um evento `google.cloud.storage.object.v1.finalized`.
3. O gatilho `ao-receber-imagem` do Eventarc utiliza Pub/Sub como transporte gerenciado e encaminha um CloudEvent ao Cloud Run.
4. A função valida os dados do evento, lê a versão específica do arquivo e realiza o processamento com Pillow.
5. A versão otimizada é gravada no bucket de saída com extensão WebP.
6. Logs estruturados e métricas ficam disponíveis no Cloud Logging e Cloud Monitoring.

O serviço de processamento permanece privado. Os buckets de entrada e saída são separados para que a gravação da imagem otimizada não acione o mesmo gatilho.

## Tecnologias

| Tecnologia | Responsabilidade |
| --- | --- |
| Python 3.12 | Implementação da função |
| Pillow | Validação, redimensionamento e conversão de imagens |
| Functions Framework | Recebimento e tratamento de CloudEvents |
| Cloud Storage | Armazenamento de originais e resultados |
| Eventarc / Pub/Sub | Entrega de eventos de criação de objetos |
| Cloud Run | Execução serverless sob demanda |
| Cloud Build / Artifact Registry | Construção e armazenamento da imagem de contêiner |
| IAM | Identidades e permissões de acesso |
| Cloud Logging / Cloud Monitoring | Registros e monitoramento da aplicação |
| Cloud Billing | Acompanhamento de custos e alertas |
| unittest | Testes automatizados |

## Regras de processamento

- Formatos aceitos: JPEG, PNG e WebP.
- Tamanho máximo do arquivo: 10 MiB.
- Limite de resolução: 20 megapixels.
- Imagens estáticas válidas são redimensionadas proporcionalmente para caber em 1200 × 1200 pixels, sem ampliar imagens menores.
- Conversão para WebP com qualidade configurada em 82.
- Tratamento de arquivos corrompidos e de objetos cuja versão original não existe mais.
- Preservação do arquivo original no bucket de entrada.
- Logs com estados `processado`, `ignorado` e `duplicado`.

## Idempotência

Sistemas orientados a eventos podem receber a mesma mensagem mais de uma vez. Para impedir que entregas duplicadas sobrescrevam o resultado, o pipeline usa o nome e a geração do objeto original na chave de saída:

```text
{nome-original}-{geracao}.webp
```

A gravação utiliza a pré-condição `if_generation_match=0`, que permite criar o objeto apenas se não houver uma versão ativa com o mesmo nome. Caso a pré-condição falhe, a aplicação registra o estado `duplicado` e encerra a operação.

No teste autenticado de repetição do evento, a requisição retornou HTTP 200, o objeto de saída permaneceu com a mesma geração e apenas um arquivo de 99.098 bytes continuou existindo no bucket de saída. O reprocessamento em memória ainda pode ocorrer antes da detecção da duplicidade na gravação.

## Estrutura do repositório

```text
processador-imagens/
├── .github/workflows/tests.yml
├── main.py
├── processamento.py
├── requirements.txt
├── test_main.py
├── test_processamento.py
├── .gcloudignore
├── .gitignore
├── docs/
│   ├── evidencias/
│   │   ├── cloud-logging.png
│   │   ├── cloud-monitoring.png
│   │   ├── comparacao-imagens.png
│   │   └── github-actions.webp
│   └── arquitetura-processador-imagens-gcp.drawio.svg
└── README.md
```

O módulo `main.py` orquestra o tratamento dos eventos e a integração com o Cloud Storage. O módulo `processamento.py` encapsula as regras de validação e otimização de imagens.

## Executar os testes localmente

Pré-requisitos: Python 3.12 e Git. Na raiz do projeto, em Linux, macOS ou Cloud Shell:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
python -m unittest discover -v
```

No Windows, execute estes comandos no PowerShell.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip check
python -m unittest discover -v
```

Os testes automatizados utilizam arquivos em memória e mocks para validar regras de processamento e comportamento da função. A execução local da suíte não depende de um deploy na nuvem.

A suíte reúne cinco testes de processamento de imagens e oito testes de tratamento de eventos.

### Cenários de integração

| Cenário | Resultado validado |
| --- | --- |
| Imagem PNG válida | Conversão para WebP e gravação do resultado |
| Extensão não permitida | Arquivo ignorado |
| Conteúdo de imagem inválido | Arquivo ignorado |
| Arquivo acima de 10 MiB | Arquivo ignorado |
| Imagem acima de 20 MP | Arquivo ignorado |
| Evento duplicado simulado | Gravação preservada, sem sobrescrita |

### Registros dos seis eventos

O Cloud Logging registrou uma conversão, quatro arquivos ignorados e uma entrega duplicada. O primeiro e o último registro apontam para o mesmo nome de saída. O teste de repetição confirmou que a geração do WebP permaneceu igual.

<details>
<summary>Ver os seis registros do Cloud Logging</summary>

![Eventos com os estados duplicado, ignorado e processado](docs/evidencias/cloud-logging.png)

</details>

### Integração contínua

O [workflow Python Tests](https://github.com/Wikten-Medeiros/gcp-serverless-image-processor/actions/workflows/tests.yml) verifica as dependências e executa a suíte com Python 3.12 a cada push na `main` e em pull requests para essa branch. Também aceita execução manual.

As duas primeiras execuções passaram. A primeira levou 22 segundos e a segunda, 30 segundos.

![Execuções aprovadas nos commits 0398495 e 85df991](docs/evidencias/github-actions.webp)

## Infraestrutura do laboratório

O ambiente foi implantado na região `us-central1`, com dois buckets Standard privados e um gatilho Eventarc associado exclusivamente ao bucket de entrada.

| Configuração do Cloud Run | Valor |
| --- | --- |
| Serviço | `otimizar-imagens` |
| Função | `processar_imagem` |
| Runtime | Python 3.12 |
| CPU | 1 vCPU |
| Memória | 1 GiB |
| Instâncias mínimas | 0 |
| Instâncias máximas configuradas | 1 |
| Concorrência configurada | 1 |
| Timeout | 180 s |
| Acesso | Autenticado |

A função recebe pelos parâmetros de ambiente `BUCKET_ENTRADA` e `BUCKET_SAIDA` os nomes dos respectivos buckets. Para reproduzir o ambiente em outro projeto, configure o faturamento, habilite as APIs e crie os buckets e as contas de serviço com as permissões necessárias. Implante a função no Cloud Run, conceda à conta de eventos a permissão para invocar o serviço e crie o gatilho do Eventarc.

### Controle de acesso

| Identidade | Responsabilidade |
| --- | --- |
| `lab-imagem` | Leitura de objetos no bucket de entrada e criação de objetos no bucket de saída |
| `lab-evento` | Recebimento de eventos e invocação do serviço Cloud Run |
| `lab-build` | Construção da aplicação para o Cloud Run |
| Agente do Cloud Storage | Publicação de eventos pelo Pub/Sub |

Os buckets utilizam acesso uniforme e prevenção de acesso público. A aplicação usa contas de serviço e credenciais do ambiente, sem chaves privadas no código-fonte.

## Observabilidade e custos

Os registros estruturados informam o estado de cada processamento e, quando aplicável, as dimensões, o tamanho original, o tamanho final e a redução percentual. O painel do Cloud Run permite acompanhar requisições, latência, inicialização do contêiner, CPU e memória.

A atividade se concentrou no período dos testes. Os recortes abaixo mostram seis gráficos da mesma janela de sete dias. A latência de inicialização mede a partida do contêiner. A latência da solicitação acompanha a requisição recebida pelo serviço.

![Solicitações, latência, instâncias, inicialização, CPU e memória no Cloud Run](docs/evidencias/cloud-monitoring.png)

### Controle de custos

O serviço foi configurado com mínimo de zero instâncias. Um orçamento mensal de R$ 10 foi configurado com alertas de 10%, 50%, 90% e 100%. Esses alertas não constituem um bloqueio automático de gastos. Armazenamento de objetos, imagens de contêiner e outros recursos podem gerar custos mesmo sem novas solicitações.

## Próximas melhorias

- Ampliar os testes de integração com diferentes resoluções, formatos e volumes de imagens.
- Instrumentar métricas específicas de tempo de processamento e redução de tamanho.
- Avaliar a otimização de trabalho repetido antes da gravação, mantendo a proteção atômica contra sobrescrita.
- Automatizar a implantação e a configuração da infraestrutura como código.

## Referências

- [Cloud Run](https://cloud.google.com/run/docs)
- [Eventarc](https://cloud.google.com/eventarc/docs)
- [Cloud Storage](https://cloud.google.com/storage/docs)
- [Pré-condições de requisição do Cloud Storage](https://cloud.google.com/storage/docs/request-preconditions)
- [Cloud Billing e orçamentos](https://cloud.google.com/billing/docs/how-to/budgets)
- [Pillow](https://pillow.readthedocs.io/)

---

Projeto desenvolvido por **Wikten Alves** para aprofundar conhecimentos em desenvolvimento backend, cloud computing e sistemas distribuídos.
