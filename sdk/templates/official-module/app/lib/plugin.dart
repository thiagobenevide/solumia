import 'package:agent_core/agent_core.dart';
import 'package:flutter/material.dart';

/// Plugin do app: listado em `plugins.g.dart` por `infra/scripts/plugins_app`.
const plugin = _PluginExample();

class _PluginExample extends PluginApp {
  const _PluginExample();

  @override
  String get id => 'solumia.example';

  @override
  int get ordem => 200;

  @override
  Modulo criar(ContextoPlugin contexto) => _ModuloExample(ApiCliente(contexto.url, cabecalhos: {'Authorization': 'Bearer ${contexto.token}'}));
}

class _ModuloExample extends Modulo {
  const _ModuloExample(this.api);

  final ApiCliente api;

  @override
  String get id => 'example';
  @override
  String get nome => 'Example';
  @override
  String get descricao => 'Módulo de exemplo';
  @override
  IconData get icone => Icons.science_outlined;

  @override
  Widget construir(BuildContext context) => const Center(child: Text('Example'));
}
