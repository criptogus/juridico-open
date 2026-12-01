# Validação — v0.3.0

## Testes automatizados

Comandos na raiz:

```sh
python -m unittest discover -s tests -v
ruff check .
python scripts/check_skills.py
git diff --check
```

A suíte local passou com 53 testes em Python 3.14.7. Cobre integridade contra blobs Git, caminhos inseguros, arquivos ignorados e alterações escondidas, YAML inválido, preservação do índice em falha, consulta literal, revisão divergente, exclusão de documentos auxiliares e de árvores de auditoria, fonte da Constituição, migração de índice, artigos com números repetidos, letras e linhas, busca e filtros por metadados, ordenação por número de artigo, consulta de artigo, verificação em lote, CLI e empacotamento das skills no wheel. Metadados YAML não são tratados como dispositivos.

O teste do workflow de sincronização usa um repositório temporário com remoto bare: o passo real de push e abertura de PR é executado com `gh` simulado, sem rede. O CI roda Python 3.11 e 3.14, `ruff`, unittest, `check_skills.py`, build do wheel, verificação das skills dentro do wheel e instalação limpa da CLI.

O checker das nove skills verifica estrutura e frontmatter, não correção jurídica.

## Amostra real

Upstream: `c9f21b4ab11aa0d7ca6fe861d75028e94219c2d6`.

Checkout sparse com a Constituição, três Markdown auxiliares e os decretos federais de 2024: 474 arquivos Markdown materializados. Índice v3 contém **471 normas**, **4.069 segmentos** (artigos e preâmbulos) e **3 documentos excluídos** (README, COBERTURA, PROGRESSO). O README do upstream não aparece na busca. O art. 5 retorna duas ocorrências, preservadas separadamente: linhas 67–281 e 5565–5575.

Tempo de construção: 3,7 s em Python 3.14.7 (macOS, Apple Silicon). Índice: 6,3 MB. Pico de memória do processo Python: 36 MB; o processo `git ls-files` chega a ~500 MB porque lê o índice completo do submódulo (≈1,5 milhão de entradas), inclusive as não materializadas pelo checkout sparse. A CLI não mantém esse volume em memória: cada entrada é lida em fluxo e descartada.

Quatro referências (duas de busca e duas de artigo) foram verificadas em lote pela CLI: `verified: true`, `total: 4`, `ok: 4`.

Fonte extraída: https://www.planalto.gov.br/ccivil_03/constituicao/constituicaocompilado.htm

SHA-256 da Constituição: `32619869bc81b4eb97e0ec344daa7295fe581701a8e7804a5bf5039ec4f71774`.

## Escala do acervo

O índice Git do upstream lista **1.259.982 arquivos Markdown**. O filtro conservador de raízes normativas aceita **1.218.987** e exclui **40.995** (3,3%): documentação, `_*`, `candidatos/`, `snapshots/`, `backup/` e `auditorias/`. A distribuição dos candidatos é `estaduais` 703.353, `reguladores` 273.448, `federal` 191.564, `municipais` 38.760, `jurisprudencia` 11.700, `tratados` 161 e a Constituição.

O acervo integral **não** foi indexado nesta validação: o tempo e o espaço dependem de materializar ~8 GB e não foram medidos. Não há estimativa de duração para o corpus completo.

## Avaliação das skills

[Resultados e método](../evals/README.md): sete solicitações sintéticas executadas uma vez e avaliadas qualitativamente. Não houve revisão jurídica profissional nem medição de acurácia em casos completos. As respostas integrais estão registradas; limitações de cobertura e reprodutibilidade são explícitas.

## Limites

A classificação conservadora pode excluir documentos sem metadados obrigatórios. A extração de artigos não consolida vigência, redações históricas ou formatos não reconhecidos. Resultados não constituem parecer ou consulta profissional. A API de baixo nível sem `entries` serve a fixtures; use a CLI para comparar conteúdo à revisão Git.

Consultas por número de artigo apenas colocam primeiro os dispositivos com aquele número; não escolhem a redação aplicável nem resolvem numeração repetida entre anexos. `--excluir-revogadas` depende do metadado `revogada` da fonte e não prova vigência.

Consulte [as execuções](https://github.com/criptogus/juridico-open/actions) para o estado da revisão atual. A sincronização remota sem mudança upstream foi validada; a criação de PR com mudança real foi exercitada apenas em repositório local temporário.
