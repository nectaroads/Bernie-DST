# Bernie-DST

O mod está em `modification/` e a ponte do Discord em `robot/`.

## Operação na VPS

```sh
ops/dst-remote status
ops/dst-remote check
ops/dst-remote update
ops/dst-remote restart
```

O atalho SSH usa `.git/bernie/ssh` neste checkout. Na VPS, o controle está
em `/opt/bernie-dst/ops/dst-control.py` e os shards são
`bernie-dst@Master` e `bernie-dst@Caves`.

Com o cluster ativo, o timer verifica se há atualizações. O SteamCMD
baixa o pacote do Workshop para uma pasta de preparação antes de qualquer
reinício. Com o cluster vazio, o serviço aplica a atualização confirmada
sem aviso. Se há jogadores online, o bot avisa e aguarda até dez minutos.
Se o cluster já estiver parado, `update` instala as atualizações disponíveis
sem iniciá-lo. A ponte usa o canal `CHATROOM` e lê
`BERNIE_DISCORD_URL` e `BERNIE_GITHUB_URL` em `/etc/bernie-dst/bot.env`.

## Publicação no Workshop

Com o cliente Steam aberto na conta dona do item, publique uma cópia
limpa do mod. O publicador atualiza o conteúdo e a etiqueta de versão
que o jogo usa para reconhecer o pacote.

```sh
release=$(mktemp -d)
git archive HEAD modification | tar -xf - -C "$release"
python3 tools/publish-workshop.py "$release/modification" --notes "Notas da versão"
```

## Teste do mod

Em um servidor e cliente de teste, disponibilize `modification/` como
uma pasta de mesmo nome dentro de `mods/` e habilite esse nome no
`modoverrides.lua` do servidor. Em produção, os shards estão configurados
para o item Workshop `3583692042`.

Ao adicionar ou remover arquivos Lua do mod, rode
`python3 tools/refresh-integrity.py` antes de distribuir o pacote.
O checksum é uma verificação de compatibilidade dos arquivos Lua enviados
com o Bernie. Um cliente modificado pode omitir ou falsificar o relato.
