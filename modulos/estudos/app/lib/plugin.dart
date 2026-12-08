import 'package:agent_core/agent_core.dart';
import 'package:flutter/widgets.dart';

import 'agent_estudos.dart';

/// Plugin do app (ARCHITECTURE §9): listado em `plugins.g.dart`. Projetos de leitura abrem o
/// trecho na página do PDF pelo leitor que outro plugin oferecer ([AbrirNoLeitor]).
const plugin = _PluginEstudos();

class _PluginEstudos extends PluginApp {
  const _PluginEstudos();

  @override
  String get id => 'solumia.estudos';

  @override
  int get ordem => 60;

  @override
  Modulo criar(ContextoPlugin contexto) =>
      StudiesModule(url: contexto.url, token: contexto.token, openInFile: _Leitor(contexto).abrir);
}

class _Leitor {
  const _Leitor(this.contexto);

  final ContextoPlugin contexto;

  Future<void> abrir(BuildContext context, String arquivoId, int pagina) async {
    final leitor = contexto.servico<AbrirNoLeitor>();
    if (leitor != null) await leitor.abrir(context, arquivoId, pagina);
  }
}
