import 'package:agent_core/agent_core.dart';
import 'package:flutter/material.dart';

/// Módulo Plugins (ARCHITECTURE §9.5): faz parte do núcleo e não pode ser removido. Instala,
/// liga/desliga, atualiza e remove os plugins oficiais (já compilados no app) e os da comunidade
/// (UI declarativa). Desligar ou remover não apaga os dados do plugin.
class ModuloPlugins extends Modulo {
  const ModuloPlugins({required this.api, required this.aoMudar});

  final ApiCliente api;

  /// Chamado depois de ligar/desligar/instalar: o app remonta a navegação.
  final VoidCallback aoMudar;

  @override
  String get id => 'plugins';
  @override
  String get nome => 'Plugins';
  @override
  String get descricao => 'Instalar, ligar e remover módulos oficiais e da comunidade';
  @override
  IconData get icone => Icons.extension_outlined;
  @override
  double? get larguraMaxima => 1000;

  @override
  Widget construir(BuildContext context) => TelaPlugins(api: api, aoMudar: aoMudar);
}

class TelaPlugins extends StatefulWidget {
  const TelaPlugins({super.key, required this.api, required this.aoMudar});

  final ApiCliente api;
  final VoidCallback aoMudar;

  @override
  State<TelaPlugins> createState() => _TelaPluginsState();
}

class _TelaPluginsState extends State<TelaPlugins> {
  Map<String, dynamic>? _lista;
  List<dynamic>? _catalogo;
  String? _erro;
  // load failures: the tab shows the error with "try again" instead of an endless spinner
  ApiErro? _erroLista;
  ApiErro? _erroCatalogo;
  bool _ocupado = false;
  bool _mudou = false;

  @override
  void initState() {
    super.initState();
    _carregar();
  }

  @override
  void dispose() {
    if (_mudou) widget.aoMudar();
    super.dispose();
  }

  Future<void> _carregar() async {
    try {
      final lista = await widget.api.get('/api/plugins');
      if (mounted) {
        setState(() {
          _lista = Map<String, dynamic>.from(lista as Map);
          _erroLista = null;
        });
      }
    } on ApiErro catch (e) {
      if (mounted) setState(() => _erroLista = e);
    }
  }

  Future<void> _carregarCatalogo() async {
    try {
      final catalogo = await widget.api.get('/api/plugins/catalogo');
      if (mounted) {
        setState(() {
          _catalogo = catalogo as List;
          _erroCatalogo = null;
        });
      }
    } on ApiErro catch (e) {
      if (mounted) setState(() => _erroCatalogo = e);
    }
  }

  Future<void> _executar(Future<dynamic> Function() acao) async {
    setState(() {
      _ocupado = true;
      _erro = null;
    });
    try {
      final resposta = await acao();
      _mudou = true;
      if (resposta is Map && resposta['oficiais'] != null) {
        if (mounted) setState(() => _lista = Map<String, dynamic>.from(resposta));
      } else {
        await _carregar();
      }
    } on ApiErro catch (e) {
      if (mounted) setState(() => _erro = mensagemDeErro(e));
    } finally {
      if (mounted) setState(() => _ocupado = false);
    }
  }

  Future<void> _ligar(Map<String, dynamic> plugin) async {
    final permissoes = <String>[];
    for (final p in (plugin['permissoes'] as List? ?? const [])) {
      permissoes.add('$p');
    }
    if (permissoes.isNotEmpty) {
      final aceitou = await _pedirConsentimento(plugin['nome'].toString(), permissoes);
      if (aceitou != true) return;
    }
    await _executar(() => widget.api.post('/api/plugins/${plugin['id']}/ligar', {'permissoes_aceitas': permissoes}));
  }

  Future<bool?> _pedirConsentimento(String nome, List<String> permissoes) => showDialog<bool>(
    context: context,
    builder: (context) => AlertDialog(
      title: Text('Permitir $nome?'),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('O plugin poderá:'),
          const SizedBox(height: 8),
          for (final p in permissoes) Text('• ${descreverPermissao(p)}'),
        ],
      ),
      actions: [
        TextButton(onPressed: () => Navigator.of(context).pop(false), child: const Text('Cancelar')),
        FilledButton(onPressed: () => Navigator.of(context).pop(true), child: const Text('Permitir e ligar')),
      ],
    ),
  );

  Future<void> _remover(Map<String, dynamic> plugin, bool oficial) async {
    var manterDados = true;
    final confirmou = await showDialog<bool>(
      context: context,
      builder: (context) => StatefulBuilder(
        builder: (context, mudar) => AlertDialog(
          title: Text('Remover ${plugin['nome']}?'),
          content: oficial
              ? const Text('O módulo some da navegação; os dados ficam guardados e voltam ao reinstalar.')
              : CheckboxListTile(
                  value: manterDados,
                  onChanged: (v) => mudar(() => manterDados = v ?? true),
                  title: const Text('Manter os dados do plugin'),
                ),
          actions: [
            TextButton(onPressed: () => Navigator.of(context).pop(false), child: const Text('Cancelar')),
            FilledButton(onPressed: () => Navigator.of(context).pop(true), child: const Text('Remover')),
          ],
        ),
      ),
    );
    if (confirmou != true) return;
    await _executar(() => widget.api.delete('/api/plugins/${plugin['id']}?manter_dados=$manterDados'));
  }

  Future<void> _adicionarIndice(String nome, String url, String chave) async {
    await _executar(() => widget.api.post('/api/plugins/indices', {'nome': nome, 'url': url, 'chave': chave}));
    _catalogo = null;
  }

  Future<void> _instalar(String origem, String sha256, {String assinatura = '', String indice = ''}) async {
    await _executar(
      () => widget.api.post('/api/plugins/instalar', {
        'origem': origem,
        'sha256': sha256,
        'assinatura': assinatura,
        'indice': indice,
      }),
    );
  }

  @override
  Widget build(BuildContext context) {
    final lista = _lista;
    return DefaultTabController(
      length: 3,
      child: Column(
        children: [
          TabBar(
            onTap: (i) {
              if (i == 1 && _catalogo == null) _carregarCatalogo();
            },
            tabs: const [Tab(text: 'Instalados'), Tab(text: 'Catálogo'), Tab(text: 'Desenvolvedor')],
          ),
          if (_ocupado) const LinearProgressIndicator(),
          if (_erro != null)
            Padding(
              padding: const EdgeInsets.all(8),
              child: Text(_erro!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
            ),
          Expanded(
            child: TabBarView(
              children: [
                _telaInstalados(lista),
                _telaCatalogo(),
                _AbaDesenvolvedor(aoInstalar: _instalar, aoAdicionarIndice: _adicionarIndice),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _instalados(Map<String, dynamic> lista) {
    final itens = <Widget>[const ListTile(title: Text('Oficiais'))];
    for (final p in (lista['oficiais'] as List)) {
      final plugin = Map<String, dynamic>.from(p as Map);
      itens.add(_linha(plugin, oficial: true));
    }
    itens.add(const ListTile(title: Text('Comunidade')));
    final comunidade = lista['comunidade'] as List;
    if (comunidade.isEmpty) {
      itens.add(const ListTile(subtitle: Text('Nenhum plugin da comunidade instalado.')));
    }
    for (final p in comunidade) {
      final plugin = Map<String, dynamic>.from(p as Map);
      itens.add(_linha(plugin, oficial: false));
    }
    return ListView(children: itens);
  }

  Widget _linha(Map<String, dynamic> plugin, {required bool oficial}) {
    final ligado = plugin['ligado'] == true;
    final versao = plugin['versao'] == null ? '' : ' · v${plugin['versao']}';
    return ListTile(
      leading: Icon(oficial ? Icons.verified_outlined : Icons.extension_outlined),
      title: Text('${plugin['nome']}$versao'),
      subtitle: Text(oficial ? '${plugin['id']}' : '${plugin['descricao'] ?? plugin['id']}'),
      trailing: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (!oficial)
            IconButton(
              tooltip: 'Atualizar',
              icon: const Icon(Icons.update),
              onPressed: _ocupado
                  ? null
                  : () => _executar(() => widget.api.post('/api/plugins/${plugin['id']}/atualizar')),
            ),
          IconButton(
            tooltip: 'Remover',
            icon: const Icon(Icons.delete_outline),
            onPressed: _ocupado || (oficial && !ligado) ? null : () => _remover(plugin, oficial),
          ),
          Switch(
            value: ligado,
            onChanged: _ocupado
                ? null
                : (v) {
                    if (!v) {
                      _executar(() => widget.api.post('/api/plugins/${plugin['id']}/desligar'));
                    } else if (oficial) {
                      _executar(() => widget.api.post('/api/plugins/${plugin['id']}/ligar', {}));
                    } else {
                      _ligar(plugin);
                    }
                  },
          ),
        ],
      ),
    );
  }

  Widget _telaInstalados(Map<String, dynamic>? lista) {
    if (lista != null) return _instalados(lista);
    final erro = _erroLista;
    if (erro != null) return ErroComRetry(erro: erro, tentar: _tentarLista);
    return const Center(child: CircularProgressIndicator());
  }

  void _tentarLista() {
    setState(() => _erroLista = null);
    _carregar();
  }

  void _tentarCatalogo() {
    setState(() => _erroCatalogo = null);
    _carregarCatalogo();
  }

  Widget _telaCatalogo() {
    final catalogo = _catalogo;
    final erro = _erroCatalogo;
    if (catalogo == null && erro != null) return ErroComRetry(erro: erro, tentar: _tentarCatalogo);
    if (catalogo == null) return const Center(child: CircularProgressIndicator());
    if (catalogo.isEmpty) {
      return const Center(child: Text('Nenhum índice configurado. Adicione um na aba Desenvolvedor.'));
    }
    final itens = <Widget>[];
    for (final e in catalogo) {
      final entrada = Map<String, dynamic>.from(e as Map);
      if (entrada['erro'] != null) {
        itens.add(ListTile(title: Text('Índice ${entrada['indice']}'), subtitle: Text('${entrada['erro']}')));
        continue;
      }
      itens.add(
        ListTile(
          leading: Icon(entrada['verificado'] == true ? Icons.verified : Icons.extension_outlined),
          title: Text('${entrada['nome']} · v${entrada['versao']}'),
          subtitle: Text(
            '${entrada['descricao'] ?? ''}\n${entrada['autor'] ?? ''} · ${entrada['indice']}'
            '${entrada['assinado'] == true ? ' · assinado (Ed25519)' : ''}',
          ),
          isThreeLine: true,
          trailing: FilledButton(
            onPressed: _ocupado
                ? null
                : () => _instalar(
                    '${entrada['url']}',
                    '${entrada['sha256']}',
                    assinatura: '${entrada['assinatura'] ?? ''}',
                    indice: '${entrada['indice']}',
                  ),
            child: const Text('Instalar'),
          ),
        ),
      );
    }
    return ListView(children: itens);
  }
}

/// Texto da permissão mostrado no consentimento.
String descreverPermissao(String permissao) {
  final partes = permissao.split(':');
  final escopo = partes.length > 1 ? partes.sublist(1).join(':') : '';
  switch (partes.first) {
    case 'llm.chat':
      return 'conversar com a IA local';
    case 'storage':
      return 'guardar dados próprios';
    case 'notes.read':
      return escopo.isEmpty ? 'ler todas as notas' : 'ler as notas de $escopo';
    case 'notes.write':
      return escopo.isEmpty ? 'criar notas em qualquer pasta' : 'criar notas em $escopo';
    case 'events.publish':
      return 'publicar eventos $escopo';
    case 'events.subscribe':
      return 'receber eventos $escopo';
    case 'worker':
      return 'rodar a tarefa "$escopo" no PC';
    case 'net':
      return 'acessar $escopo pela internet';
  }
  return permissao;
}

class _AbaDesenvolvedor extends StatefulWidget {
  const _AbaDesenvolvedor({required this.aoInstalar, required this.aoAdicionarIndice});

  final Future<void> Function(String origem, String sha256) aoInstalar;
  final Future<void> Function(String nome, String url, String chave) aoAdicionarIndice;

  @override
  State<_AbaDesenvolvedor> createState() => _AbaDesenvolvedorState();
}

class _AbaDesenvolvedorState extends State<_AbaDesenvolvedor> {
  final _origem = TextEditingController();
  final _sha = TextEditingController();
  final _indiceNome = TextEditingController();
  final _indiceUrl = TextEditingController();
  final _indiceChave = TextEditingController();

  @override
  void dispose() {
    _origem.dispose();
    _sha.dispose();
    _indiceNome.dispose();
    _indiceUrl.dispose();
    _indiceChave.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(16),
    children: [
      const Text('Instalar de uma URL (zip ou tar.gz, com SHA-256) ou de uma pasta no servidor.'),
      const SizedBox(height: 12),
      TextField(controller: _origem, decoration: const InputDecoration(labelText: 'URL ou pasta')),
      TextField(controller: _sha, decoration: const InputDecoration(labelText: 'SHA-256 (obrigatório para URL)')),
      const SizedBox(height: 12),
      Align(
        alignment: Alignment.centerLeft,
        child: FilledButton(
          onPressed: () => widget.aoInstalar(_origem.text.trim(), _sha.text.trim()),
          child: const Text('Instalar'),
        ),
      ),
      const Divider(height: 40),
      const Text('Adicionar um índice (JSON {"plugins": [...]} num repositório git, por HTTPS).'),
      const SizedBox(height: 12),
      TextField(controller: _indiceNome, decoration: const InputDecoration(labelText: 'Nome do índice')),
      TextField(controller: _indiceUrl, decoration: const InputDecoration(labelText: 'URL https://...')),
      TextField(
        controller: _indiceChave,
        decoration: const InputDecoration(
          labelText: 'Chave pública Ed25519 (base64; opcional)',
          helperText: 'Com a chave, só instalam pacotes assinados por ela.',
        ),
      ),
      const SizedBox(height: 12),
      Align(
        alignment: Alignment.centerLeft,
        child: OutlinedButton(
          onPressed: () =>
              widget.aoAdicionarIndice(_indiceNome.text.trim(), _indiceUrl.text.trim(), _indiceChave.text.trim()),
          child: const Text('Adicionar índice'),
        ),
      ),
    ],
  );
}
