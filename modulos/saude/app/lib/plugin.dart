import 'package:agent_core/agent_core.dart';

import 'agent_saude.dart';

/// Plugin do app (ARCHITECTURE §9): listado em `plugins.g.dart`.
const plugin = _PluginSaude();

class _PluginSaude extends PluginApp {
  const _PluginSaude();

  @override
  String get id => 'solumia.saude';

  @override
  int get ordem => 50;

  @override
  Modulo criar(ContextoPlugin contexto) => HealthModule(url: contexto.url, token: contexto.token);
}
