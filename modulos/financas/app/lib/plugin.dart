import 'package:agent_core/agent_core.dart';

import 'agent_financas.dart';

/// Plugin do app (ARCHITECTURE §9): listado em `plugins.g.dart`.
const plugin = _PluginFinancas();

class _PluginFinancas extends PluginApp {
  const _PluginFinancas();

  @override
  String get id => 'solumia.financas';

  @override
  int get ordem => 80;

  @override
  Modulo criar(ContextoPlugin contexto) => FinanceModule(url: contexto.url, token: contexto.token);
}
