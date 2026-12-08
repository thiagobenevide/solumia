import 'package:agent_core/agent_core.dart';

import 'agent_notas.dart';

/// Plugin do app (ARCHITECTURE §9): listado em `plugins.g.dart`.
const plugin = _PluginNotas();

class _PluginNotas extends PluginApp {
  const _PluginNotas();

  @override
  String get id => 'solumia.notas';

  @override
  int get ordem => 30;

  @override
  Modulo criar(ContextoPlugin contexto) => NotesModule(url: contexto.url, token: contexto.token);
}
