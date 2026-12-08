import 'package:agent_core/agent_core.dart';

import 'agent_design.dart';

/// Plugin do app (ARCHITECTURE §9): listado em `plugins.g.dart`.
const plugin = _PluginDesign();

class _PluginDesign extends PluginApp {
  const _PluginDesign();

  @override
  String get id => 'solumia.design';

  @override
  int get ordem => 90;

  @override
  Modulo criar(ContextoPlugin contexto) => ModuloDesign(url: contexto.url, token: contexto.token);
}
