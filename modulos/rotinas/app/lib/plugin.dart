import 'package:agent_core/agent_core.dart';

import 'agent_rotinas.dart';

/// Plugin do app (ARCHITECTURE §9): listado em `plugins.g.dart`.
const plugin = _PluginRotinas();

class _PluginRotinas extends PluginApp {
  const _PluginRotinas();

  @override
  String get id => 'solumia.rotinas';

  @override
  int get ordem => 70;

  @override
  Modulo criar(ContextoPlugin contexto) => RoutinesModule(url: contexto.url, token: contexto.token);
}
