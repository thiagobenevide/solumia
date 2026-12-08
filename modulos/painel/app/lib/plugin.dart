import 'package:agent_core/agent_core.dart';

import 'agent_painel.dart';

/// Plugin do app (ARCHITECTURE §9): listado em `plugins.g.dart`.
const plugin = _PluginPainel();

class _PluginPainel extends PluginApp {
  const _PluginPainel();

  @override
  String get id => 'solumia.painel';

  @override
  int get ordem => 10;

  @override
  Modulo criar(ContextoPlugin contexto) => PanelModule(url: contexto.url, token: contexto.token);
}
