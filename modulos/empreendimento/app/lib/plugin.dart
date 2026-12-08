import 'package:agent_core/agent_core.dart';

import 'agent_empreendimento.dart';

/// Plugin do app (ARCHITECTURE §9): listado em `plugins.g.dart`.
const plugin = _PluginEmpreendimento();

class _PluginEmpreendimento extends PluginApp {
  const _PluginEmpreendimento();

  @override
  String get id => 'solumia.empreendimento';

  @override
  int get ordem => 20;

  @override
  Modulo criar(ContextoPlugin contexto) => BusinessModule(pipelineUrl: contexto.urlEsteira, url: contexto.url, token: contexto.token);
}
