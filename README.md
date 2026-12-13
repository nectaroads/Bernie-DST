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

Com o cluster ativo, o timer consulta as versões a cada cinco minutos.
Uma atualização aceita pelo serviço agenda o reinício para dez minutos
depois do aviso. Com o cluster parado, `update` aplica as atualizações
disponíveis e mantém os shards parados. A ponte usa o canal `CHATROOM` e
lê `BERNIE_DISCORD_URL` e `BERNIE_GITHUB_URL` em
`/etc/bernie-dst/bot.env` na VPS.

## Teste do mod

Em um servidor e cliente de teste, disponibilize `modification/` como
uma pasta de mesmo nome dentro de `mods/` e habilite esse nome no
`modoverrides.lua` do servidor. Em produção, os shards estão configurados
para o item Workshop `3583692042`.

Ao adicionar ou remover arquivos Lua do mod, rode
`python3 tools/refresh-integrity.py` antes de distribuir o pacote.
O checksum é uma verificação de compatibilidade dos arquivos Lua enviados
com o Bernie. Um cliente modificado pode omitir ou falsificar o relato.
