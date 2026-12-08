# Plugin index

An index is a JSON file served over HTTPS (usually raw from a git repository):

```json
{"plugins": [IndexEntry, ...]}
```

`IndexEntry` is defined in `sdk/contracts/contracts.json` (id, nome, versao, descricao, autor,
permissoes, url, sha256, assinatura, screenshots).

Signing (Ed25519): an index may have a key pair (`solumia plugin keygen index.pem`, keep the private
key outside the repository). Its public key goes to the store (`GATEWAY_PLUGINS_CHAVE_OFICIAL`,
`GATEWAY_PLUGINS_CHAVE_COMUNIDADE`, or the key field when adding an index); then every package of
that index installs only with `assinatura` valid over the archive bytes, and only the official index
with a key shows the "verified" badge. `solumia plugin pack <folder> <url> --key index.pem` signs. The archive at `url` is a zip or tar.gz with `plugin.toml` at
its root or inside a single top folder; the store refuses it if the SHA-256 differs.

Built in: the official and community indices (`GATEWAY_PLUGINS_INDICE_OFICIAL`,
`GATEWAY_PLUGINS_INDICE_COMUNIDADE`); the user adds others on the Plugins screen. Entries of the
official index carry the "verified" badge.

To publish: `infra/scripts/solumia plugin pack <folder> <base-url> [--key index.pem]`, upload the archive, append the
printed entry to the index and open a pull request on the index repository.
