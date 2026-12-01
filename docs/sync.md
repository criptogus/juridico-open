# Sincronização

`data/leis` é um gitlink fixo. O workflow diário e manual busca `ctresb/leis:main` sem checkout dos arquivos, verifica ancestralidade e gera relatório de inclusões, alterações e exclusões. Só atualiza o gitlink. Não executa código upstream, não mistura mudanças locais e não faz merge automático. Ancestralidade divergente ou erro de rede encerra a execução com falha; mantenha a revisão anterior até análise humana.

O PR contém SHAs antigo/novo e contagens. Revise mudanças de cobertura, fontes, anexos e qualidade; sincronização não é validação jurídica. Para aplicar um PR aprovado localmente: `git submodule update --init` (pode baixar todo o acervo). Usuários de sparse checkout podem atualizar a revisão manualmente preservando a seleção de arquivos.

O checkout do job persiste o token (`persist-credentials: true`) para o push do branch; sem isso o `git push` falha antes de o PR ser aberto. O GitHub precisa permitir que Actions crie PRs em Settings → Actions → General → Workflow permissions. O workflow solicita contents:write e pull-requests:write. Políticas da organização podem bloquear essa opção. Não conceda tokens amplos para contornar políticas. Se um branch de atualização já existir, o fluxo não o sobrescreve; revise-o antes de tentar novamente.

PRs gerados com GITHUB_TOKEN podem não disparar outros workflows automaticamente: execute CI manualmente na branch do PR antes de aceitar. Actions são fixadas por SHA. O workflow só é executado sobre o código próprio da branch padrão; nenhum gatilho pull_request_target é usado.

Execução manual: `gh workflow run sync-upstream.yml`. Verifique logs e PR; agendamento é best effort do GitHub, não SLA de atualização legislativa.
