import 'package:agent_core/agent_core.dart';

import 'agent_eletronica.dart';

/// Plugin do app (ARCHITECTURE §9): listado em `plugins.g.dart`.
const plugin = _PluginEletronica();

class _PluginEletronica extends PluginApp {
  const _PluginEletronica();

  @override
  String get id => 'solumia.eletronica';

  @override
  int get ordem => 100;

  @override
  Modulo criar(ContextoPlugin contexto) => ElectronicsModule(url: contexto.url, token: contexto.token);
}
