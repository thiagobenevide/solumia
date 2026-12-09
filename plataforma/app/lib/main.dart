import 'dart:async';

import 'package:agent_core/agent_core.dart';
import 'package:flutter/material.dart';

import 'atualizacao.dart';
import 'modulos.dart';
import 'plugins.g.dart';
import 'plugins_tela.dart';
import 'shell.dart';

/// Backend da plataforma (`/api/*`): `--dart-define=API_URL=https://...`. O acesso é pelo login
/// (senha + Google Authenticator); nenhuma chave fica embutida no app.
const urlApi = String.fromEnvironment('API_URL', defaultValue: 'http://localhost:48080');

/// Endereço do painel da esteira. Com API_URL da VPS, o padrão é o túnel `<API_URL>/esteira/`
/// (`infra/scripts/tunel_esteira` no PC); sem ele, o painel local. Outro: `--dart-define=ESTEIRA_URL=...`.
const urlEsteira = String.fromEnvironment(
  'ESTEIRA_URL',
  defaultValue: urlApi == 'http://localhost:48080' ? 'http://localhost:8765' : '$urlApi/esteira/',
);

void main() => runApp(const AgentApp());

/// Módulos montados com o token da sessão aberta no login: os plugins compilados no app
/// (`plugins.g.dart`, gerado por `infra/scripts/plugins_app`) que estão ligados na tela Plugins,
/// os da comunidade (UI declarativa) e a própria tela Plugins. [ligados] `null` (backend sem a
/// lista): todos os compilados.
/// Plugins that are off stay in the navigation as [ModuloDesligado] (dimmed; touching explains why):
/// [conhecidos] are the official ids the server lists; a compiled plugin outside it is "not installed".
List<Modulo> modulosDaSessao(
  String token, {
  Set<String>? ligados,
  Set<String>? conhecidos,
  List<Map<String, dynamic>> comunidade = const [],
  VoidCallback? aoMudar,
}) {
  final contexto = ContextoPlugin(url: urlApi, token: token, urlEsteira: urlEsteira);
  final api = ApiCliente(urlApi, cabecalhos: {'Authorization': 'Bearer $token'});
  final ordenados = [...pluginsApp]..sort((a, b) => a.ordem.compareTo(b.ordem));
  final compilados = <Modulo>[];
  for (final plugin in ordenados) {
    compilados.add(_moduloDoPlugin(plugin, contexto, ligados, conhecidos));
  }
  final declarativos = <Modulo>[];
  for (final plugin in comunidade) {
    final modulo = ModuloDeclarativo(
      api: api,
      id: '${plugin['id']}',
      nome: '${plugin['nome']}',
      descricao: '${plugin['descricao'] ?? ''}',
    );
    declarativos.add(plugin['ligado'] == true ? modulo : ModuloDesligado(modulo, MotivoDesligado.desligado));
  }
  return [
    ...compilados,
    ...declarativos,
    ModuloPlugins(api: api, aoMudar: aoMudar ?? () {}),
    ...modulosEmBreve,
  ];
}

/// [ligados] null (server without the list): every compiled plugin is usable.
Modulo _moduloDoPlugin(PluginApp plugin, ContextoPlugin contexto, Set<String>? ligados, Set<String>? conhecidos) {
  final modulo = plugin.criar(contexto);
  if (ligados == null || ligados.contains(plugin.id)) return modulo;
  final instalado = conhecidos == null || conhecidos.contains(plugin.id);
  return ModuloDesligado(modulo, instalado ? MotivoDesligado.desligado : MotivoDesligado.naoInstalado);
}

class AgentApp extends StatefulWidget {
  const AgentApp({super.key});

  @override
  State<AgentApp> createState() => _AgentAppState();
}

class _AgentAppState extends State<AgentApp> {
  /// Com "Manter conectado" a sessão fica guardada no aparelho até sair, ficar 30 dias sem abrir o
  /// app (renova ao abrir e a cada dia) ou o app ser atualizado (outro build pede o login completo).
  Sessao? _sessao;
  String? _aviso;
  bool _restaurando = true;
  bool _lembrar = false;
  Timer? _renovacao;
  Future<bool>? _pedindoCodigo;

  @override
  void initState() {
    super.initState();
    NomeUsuario.carregar();
    ApiCliente.aoNaoAutorizado = () {
      if (_sessao != null) _sair('Sessão expirada. Entre de novo.');
    };
    ApiCliente.aoPedirCodigo = () => _pedindoCodigo ??= _pedirCodigo().whenComplete(() => _pedindoCodigo = null);
    Sessao.restaurar(buildAtual).then((r) {
      if (mounted) {
        setState(() {
          _sessao = r.$1;
          _aviso = r.$2;
          _restaurando = false;
        });
        if (r.$1 != null) _comecarRenovacao(r.$1!);
      }
    });
  }

  @override
  void dispose() {
    _renovacao?.cancel();
    super.dispose();
  }

  void _entrar(Sessao s, bool lembrar) {
    lembrar ? s.guardar(buildAtual) : Sessao.esquecer();
    setState(() => _sessao = s);
    if (lembrar) _comecarRenovacao(s);
  }

  /// Renova o token guardado agora e a cada 24 h. O app aberto segue com o token atual (que ainda
  /// vale): trocar o da tela recarregaria os módulos; o renovado serve na próxima abertura.
  void _comecarRenovacao(Sessao s) {
    _lembrar = true;
    var atual = s;
    Future<void> renovar() async {
      final nova = await atual.renovar(urlApi);
      if (nova == null || !_lembrar) return;
      atual = nova;
      await nova.guardar(buildAtual);
    }

    _renovacao?.cancel();
    unawaited(renovar());
    _renovacao = Timer.periodic(const Duration(hours: 24), (_) => renovar());
  }

  /// O Código (comandos no PC) pede um código do Authenticator digitado nas últimas 12 h.
  Future<bool> _pedirCodigo() async {
    final ctx = Tarefas.navegador.currentContext;
    final s = _sessao;
    if (ctx == null || s == null) return false;
    final codigo = await showDialog<String>(context: ctx, builder: (_) => const _DialogoCodigo());
    if (codigo == null) return false;
    try {
      await ApiCliente(urlApi, cabecalhos: {'Authorization': 'Bearer ${s.token}'})
          .post('/api/auth/confirmar', {'codigo': codigo});
      return true;
    } on ApiErro catch (e) {
      Tarefas.mensagens.currentState?.showSnackBar(SnackBar(content: Text(e.mensagem)));
      return false;
    }
  }

  void _sair([String? aviso]) {
    _lembrar = false;
    _renovacao?.cancel();
    Sessao.esquecer();
    setState(() {
      _sessao = null;
      _aviso = aviso;
    });
  }

  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'Solumia',
    debugShowCheckedModeBanner: false,
    navigatorKey: Tarefas.navegador,
    scaffoldMessengerKey: Tarefas.mensagens,
    theme: temaAgent(Brightness.light),
    darkTheme: temaAgent(Brightness.dark),
    themeMode: ThemeMode.dark,
    // Android 15+ desenha atrás das barras do sistema: laterais (recorte da câmera deitado) e rodapé (barra
    // de gestos) ficam livres em todas as telas; o topo fica com a AppBar de cada uma.
    builder: (context, filho) => SafeArea(top: false, child: filho!),
    home: _restaurando
        ? const Scaffold(body: Center(child: CircularProgressIndicator()))
        : _sessao == null
        ? TelaLogin(urlApi: urlApi, aviso: _aviso, aoEntrar: _entrar)
        // A chave nova recria os módulos a cada login, já com o token novo.
        : _SessaoAberta(key: ValueKey(_sessao!.token), sessao: _sessao!, aoSair: _sair),
  );
}

/// Sessão aberta: busca na tela Plugins quais módulos estão ligados e monta a navegação; ligar ou
/// desligar um plugin remonta tudo.
class _SessaoAberta extends StatefulWidget {
  const _SessaoAberta({super.key, required this.sessao, required this.aoSair});

  final Sessao sessao;
  final VoidCallback aoSair;

  @override
  State<_SessaoAberta> createState() => _SessaoAbertaState();
}

class _SessaoAbertaState extends State<_SessaoAberta> {
  late final ApiCliente _api = ApiCliente(urlApi, cabecalhos: {'Authorization': 'Bearer ${widget.sessao.token}'});
  List<Modulo>? _modulos;
  int _versao = 0;

  @override
  void initState() {
    super.initState();
    _carregar();
  }

  Future<void> _carregar() async {
    Set<String>? ligados;
    Set<String>? conhecidos;
    final comunidade = <Map<String, dynamic>>[];
    try {
      final lista = await _api.get('/api/plugins') as Map;
      ligados = {};
      conhecidos = {};
      for (final p in lista['oficiais'] as List) {
        conhecidos.add('${p['id']}');
        if (p['ligado'] == true) ligados.add('${p['id']}');
      }
      for (final p in lista['comunidade'] as List) {
        if (p['ui'] == 'declarative') comunidade.add(Map<String, dynamic>.from(p as Map));
      }
    } on Object {
      ligados = null; // backend antigo ou fora do ar: todos os módulos compilados
    }
    if (!mounted) return;
    setState(() {
      _versao++;
      _modulos = modulosDaSessao(
        widget.sessao.token,
        ligados: ligados,
        conhecidos: conhecidos,
        comunidade: comunidade,
        aoMudar: _carregar,
      );
    });
  }

  @override
  Widget build(BuildContext context) {
    final modulos = _modulos;
    if (modulos == null) return const Scaffold(body: Center(child: CircularProgressIndicator()));
    return Shell(
      key: ValueKey(_versao),
      modulos: modulos,
      aoSair: widget.aoSair,
      usuario: widget.sessao.usuario,
      api: _api,
    );
  }
}

class _DialogoCodigo extends StatefulWidget {
  const _DialogoCodigo();

  @override
  State<_DialogoCodigo> createState() => _DialogoCodigoState();
}

class _DialogoCodigoState extends State<_DialogoCodigo> {
  final _campo = TextEditingController();

  @override
  void dispose() {
    _campo.dispose();
    super.dispose();
  }

  void _confirmar() {
    final codigo = _campo.text.trim();
    if (RegExp(r'^\d{6}$').hasMatch(codigo)) Navigator.of(context).pop(codigo);
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Código do Authenticator'),
    content: Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text('O Código roda comandos no PC: confirme com o código de 6 dígitos (vale 12 h).'),
        const SizedBox(height: 12),
        TextField(
          controller: _campo,
          autofocus: true,
          keyboardType: TextInputType.number,
          maxLength: 6,
          decoration: const InputDecoration(counterText: '', hintText: '000000'),
          onSubmitted: (_) => _confirmar(),
        ),
      ],
    ),
    actions: [
      TextButton(onPressed: () => Navigator.of(context).pop(), child: const Text('Cancelar')),
      FilledButton(onPressed: _confirmar, child: const Text('Confirmar')),
    ],
  );
}
