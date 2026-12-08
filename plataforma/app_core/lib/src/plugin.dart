import 'package:flutter/widgets.dart';

import 'modulo.dart';

/// Tela de um plugin (ARCHITECTURE §9): o pacote do módulo expõe um `plugin` em `lib/plugin.dart`
/// e o app monta todos pela lista gerada (`plugins.g.dart`), sem conhecer nenhum pelo nome.
abstract class PluginApp {
  const PluginApp();

  /// O mesmo id do plugin do backend (`solumia.<m>`).
  String get id;

  /// Posição na navegação (menor primeiro).
  int get ordem;

  /// Monta o módulo com a sessão aberta no login.
  Modulo criar(ContextoPlugin contexto);
}

/// O que o app oferece a um plugin: endereço e token da API e os serviços que outros plugins
/// oferecem (um plugin nunca importa outro).
class ContextoPlugin {
  ContextoPlugin({required this.url, required this.token, this.urlEsteira = ''});

  final String url;
  final String token;

  /// Painel da esteira de vídeos (Empreendimento).
  final String urlEsteira;

  final Map<Type, Object> _servicos = {};

  void oferecer<T extends Object>(T servico) => _servicos[T] = servico;

  /// Lido na hora do uso: quem oferece pode ter sido montado depois.
  T? servico<T extends Object>() => _servicos[T] as T?;
}

/// Serviço do módulo Arquivos: abre um documento no leitor, na página pedida.
class AbrirNoLeitor {
  const AbrirNoLeitor(this.abrir);

  final Future<void> Function(BuildContext context, String arquivoId, int pagina) abrir;
}

/// Os módulos de uma sessão, na ordem dos plugins.
List<Modulo> montarPlugins(List<PluginApp> plugins, ContextoPlugin contexto) {
  final ordenados = [...plugins]..sort((a, b) => a.ordem.compareTo(b.ordem));
  final modulos = <Modulo>[];
  for (final plugin in ordenados) {
    modulos.add(plugin.criar(contexto));
  }
  return modulos;
}
