import 'package:agent_core/agent_core.dart';

import 'agent_codigo.dart';

/// Plugin do app (ARCHITECTURE §9): listado em `plugins.g.dart`.
const plugin = _PluginCodigo();

class _PluginCodigo extends PluginApp {
  const _PluginCodigo();

  @override
  String get id => 'solumia.codigo';

  @override
  int get ordem => 110;

  @override
  Modulo criar(ContextoPlugin contexto) => CodeModule(url: contexto.url, token: contexto.token);
}
