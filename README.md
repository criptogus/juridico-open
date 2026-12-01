# Jurídico Open 🇧🇷

Legislação brasileira versionada e skills abertas para criar agentes e bots jurídicos com referências verificáveis.

[![CI](https://github.com/criptogus/juridico-open/actions/workflows/ci.yml/badge.svg)](https://github.com/criptogus/juridico-open/actions/workflows/ci.yml)

O acervo vem de [ctresb/leis](https://github.com/ctresb/leis), preservado em `data/leis` como submódulo. Este projeto acrescenta busca local, proveniência e procedimentos especializados. **Cobre o acervo disponível na origem, não garante todas as leis nem vigência certificada.** Textos convertidos e OCR podem conter erros. Confira a redação aplicável e a fonte oficial antes de usar uma conclusão jurídica.

**Uso jurídico:** este projeto não presta consultoria ou representação jurídica e não substitui advogado ou advogada com inscrição regular na OAB. Quem desenvolver bots para terceiros deve avaliar o serviço efetivamente oferecido e sua supervisão profissional. Leia [os limites de uso](LEGAL.md).

## Começar com uma amostra pequena

Python >=3.11, Git e SQLite com FTS5. Execute na raiz do projeto:

```sh
git clone https://github.com/criptogus/juridico-open.git
cd juridico-open
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

Para materializar somente a amostra:

```sh
git clone --filter=blob:none --no-checkout https://github.com/ctresb/leis.git data/leis
git -C data/leis sparse-checkout set --no-cone /constituicao.md /LICENSE /README.md /COBERTURA.md /PROGRESSO.md
# Use a revisão exata registrada neste projeto:
git -C data/leis checkout "$(git rev-parse HEAD:data/leis)"
juridico-open index --corpus data/leis --output .cache/index.sqlite --progress
juridico-open search --index .cache/index.sqlite --query 'direitos' --limit 3
```

O índice da amostra inclui apenas os Markdown materializados pelo checkout sparse, excluindo documentação e arquivos auxiliares. Não é uma busca em todo o acervo. A revisão fixada referencia todo o repositório upstream.

## Usar todo o acervo

```sh
# Em checkout sparse existente:
git -C data/leis sparse-checkout disable
juridico-open index --corpus data/leis --output .cache/index.sqlite --progress
```

Para clone integral desde o início: `git clone --recurse-submodules https://github.com/criptogus/juridico-open.git`. A API do GitHub informa `size=8582635` para o upstream em 01/12/2026, cerca de 8 GB na métrica de armazenamento do repositório. Esse número não mede o download, o checkout descompactado nem o índice; reserve espaço adicional. O volume pode ser grande; o índice é construído por arquivo, mas os arquivos precisam caber no disco. A primeira versão indexa Markdown; não extrai texto de anexos PDF/imagens. Preserva anexos pelo submódulo.

## Referências verificáveis

A busca é por dispositivo: cada resultado aponta o artigo e as linhas no arquivo. Palavras são unidas por AND, sem aceitar operadores FTS do usuário. Quando a consulta é um número de artigo (`Art. 5º`), dispositivos com esse número vêm primeiro. Saída JSON contém `path`, `commit`, `sha256`, `source_url`, `source_origin`, `metadata`, `article_number`, `line_start`, `line_end`, `section` e `snippet`; `article_number` é `null` no preâmbulo (título/ementa). O trecho é uma pista: leia o documento completo. Fonte ausente permanece `null`. A Constituição recupera o link oficial da indicação de fonte em seu cabeçalho, quando presente. A indexação aceita a Constituição e documentos em pastas normativas com os campos `titulo`, `tipo`, `numero` e `fonte`; arquivos auxiliares e árvores de auditoria (`_*`, `candidatos/`, `snapshots/`, `backup/`) são excluídos. O relatório informa quantos documentos foram excluídos. Essa classificação é conservadora e pode excluir documentos sem metadados; não certifica cobertura.

Índices de schema anterior (v0.1.0 e v0.2.0) precisam ser reconstruídos. A ferramenta recusa schema diferente do atual (`3`).

### Buscar e filtrar

```sh
juridico-open search --index .cache/index.sqlite --query 'jornada' --limit 10
juridico-open search --index .cache/index.sqlite --query 'jornada' --jsonl
juridico-open search --index .cache/index.sqlite --query 'jornada' --tipo 'Lei Ordinária'
juridico-open search --index .cache/index.sqlite --query 'jornada' --uf SP --ano 2017
juridico-open search --index .cache/index.sqlite --query 'jornada' --versao compilada
juridico-open search --index .cache/index.sqlite --query 'jornada' --excluir-revogadas
juridico-open info --index .cache/index.sqlite
```

`--excluir-revogadas` remove apenas normas cujo metadado `revogada` é verdadeiro; ausência do campo não prova vigência. Filtros comparam metadados do frontmatter e não interpretam o ordenamento. `--jsonl` emite um objeto por linha.

### Consultar artigo

```sh
juridico-open article --index .cache/index.sqlite --path constituicao.md --number 5
```

Retorna o texto, `line_start`, `line_end`, `section` e a proveniência do documento. Se a numeração se repetir (por exemplo, no ADCT), retorna todas as ocorrências; não escolhe a aplicável ao caso. A extração reconhece cabeçalhos no início da linha (`Art. 1º`, `**Art. 10.**`, `Art. 1º-A`); formatos não reconhecidos exigem leitura integral. Não consolida redações históricas nem interpreta tachados. A verificação também confere texto e linhas dos resultados de artigo.

Salve um objeto de resultado em `.cache/reference.json`:

```sh
juridico-open verify --corpus data/leis --reference .cache/reference.json
```

Para conferir um lote (JSON array ou JSONL), a saída lista cada item e o código é 1 se qualquer referência falhar:

```sh
juridico-open verify --corpus data/leis --references .cache/references.json
```

Saída `verified: true` comprova integridade e revisão do checkout limpo, não vigência ou interpretação. Códigos: 0 sucesso, 1 referência não verificada, 2 erro de entrada/execução. `index` recusa checkout sujo. Índice anterior é preservado se um arquivo falhar; a falha identifica o arquivo.

## Skills e agentes

| Skill | Uso |
|---|---|
| [Pesquisa jurídica](skills/pesquisa-juridica/SKILL.md) | Localização e leitura de normas |
| [Tributário](skills/tributario/SKILL.md) | Tributos, obrigações e cenários de cálculo |
| [Trabalhista](skills/trabalhista/SKILL.md) | Vínculo, jornada, instrumentos coletivos e triagem |
| [Civil](skills/civil/SKILL.md) | Contratos, obrigações e responsabilidade |
| [Societário](skills/societario/SKILL.md) | Constituição, governança e operações |
| [Consumidor](skills/consumidor/SKILL.md) | Relações de consumo e reclamações |
| [Administrativo](skills/administrativo/SKILL.md) | Atos, licitações e contratos públicos |
| [Previdenciário](skills/previdenciario/SKILL.md) | Regimes, contribuições e benefícios |
| [Proteção de dados](skills/protecao-de-dados/SKILL.md) | Fluxos de dados, bases legais e privacidade |

Liste ou copie as skills empacotadas:

```sh
juridico-open skills
juridico-open skills --copy ~/.codex/skills
```

Copie a pasta desejada para o diretório de skills do seu agente (no Codex, `~/.codex/skills/`) ou carregue seu `SKILL.md` nas instruções da aplicação. Skills são instruções portáveis, não modelos treinados nem garantia de competência jurídica. A CLI pode ser encapsulada como ferramenta somente leitura por qualquer framework; não exige provedor de LLM.

Roteiros: [pesquisa](examples/pesquisa.md), [contratos](examples/contratos.md), [triagem trabalhista](examples/triagem-trabalhista.md). Não há bot hospedado nem conector de WhatsApp/Telegram nesta versão. Nenhum documento é enviado automaticamente a serviços de IA.

## Atualização e qualidade

[Sincronização](docs/sync.md): verificação diária às 06:00 UTC (03:00 em São Paulo), PR quando houver mudança, sem merge automático. A execução depende do GitHub Actions e das políticas de permissões da conta.

[Validação](docs/validation.md) distingue testes offline, smoke test real e limites. [Avaliação das skills](evals/README.md) registra sete casos sintéticos executados, com respostas e limites; não certifica qualidade jurídica. Para contribuir: [CONTRIBUTING.md](CONTRIBUTING.md).

## Licença e atribuição

Código e skills próprios: [MIT](LICENSE). Acervo: [ctresb/leis](https://github.com/ctresb/leis), autoria e condições preservadas em [NOTICE](NOTICE) e na licença upstream. As condições do acervo não são substituídas pela licença deste projeto. Sem afiliação presumida com o upstream.
