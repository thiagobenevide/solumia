import 'package:agent_core/agent_core.dart';
import 'package:flutter/widgets.dart';

import 'agent_arquivos.dart';

/// Plugin do app (ARCHITECTURE §9): listado em `plugins.g.dart`. Oferece o leitor aos outros
/// plugins ([AbrirNoLeitor]).
const plugin = _PluginArquivos();

class _PluginArquivos extends PluginApp {
  const _PluginArquivos();

  @override
  String get id => 'solumia.arquivos';

  @override
  int get ordem => 40;

  @override
  Modulo criar(ContextoPlugin contexto) {
    final modulo = FilesModule(url: contexto.url, token: contexto.token);
    contexto.oferecer(AbrirNoLeitor(_Leitor(modulo.api).abrir));
    return modulo;
  }
}

class _Leitor {
  const _Leitor(this.api);

  final FilesApi api;

  Future<void> abrir(BuildContext context, String arquivoId, int pagina) async {
    final arquivo = await api.fetch(arquivoId);
    if (context.mounted) await openFile(context, api, arquivo, page: pagina, read: true);
  }
}
