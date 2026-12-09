import 'package:agent_core/agent_core.dart';
import 'package:flutter/material.dart';

/// Módulos do documento de arquitetura que ainda não têm telas. Cada um sai daqui quando o pacote
/// `modulos/<id>/app` existir.
const modulosEmBreve = [
];

class ModuloEmBreve extends Modulo {
  const ModuloEmBreve(this.id, this.nome, this.descricao, this.icone);

  @override
  final String id;
  @override
  final String nome;
  @override
  final String descricao;
  @override
  final IconData icone;

  @override
  bool get disponivel => false;

  @override
  Widget construir(BuildContext context) => Center(
    child: Column(
      mainAxisSize: MainAxisSize.min,
      spacing: 12,
      children: [
        Icon(icone, size: 56, color: Theme.of(context).colorScheme.outline),
        Text(nome, style: Theme.of(context).textTheme.headlineSmall),
        Text(descricao),
        const Chip(label: Text('em breve')),
      ],
    ),
  );
}

/// Why a plugin's module is not usable: switched off in the Plugins screen, or compiled into the app but
/// missing on the server (backend older than the app, or a community plugin that was removed).
enum MotivoDesligado { desligado, naoInstalado }

/// A plugin's module kept in the navigation while it cannot be used: dimmed, and touching it shows
/// [avisarDesligado] instead of opening a tab. Background work ([iniciar]) is not started.
class ModuloDesligado extends Modulo {
  const ModuloDesligado(this.base, this.motivo);

  final Modulo base;
  final MotivoDesligado motivo;

  @override
  String get id => base.id;
  @override
  String get nome => base.nome;
  @override
  String get descricao => base.descricao;
  @override
  IconData get icone => base.icone;
  @override
  bool get disponivel => false;

  String get titulo => motivo == MotivoDesligado.desligado ? '$nome está desligado' : '$nome não está instalado';

  String get explicacao => motivo == MotivoDesligado.desligado
      ? 'Este módulo foi desligado na tela Plugins. Os dados dele continuam guardados; ligue de novo para voltar a usar.'
      : 'Este módulo não está instalado no servidor (o servidor pode estar numa versão anterior à do app, '
            'ou o plugin foi removido). Instale ou atualize o servidor para usar.';

  /// Shown only if a saved layout reopens it: the same explanation as the dialog.
  @override
  Widget construir(BuildContext context) => Center(
    child: Padding(
      padding: const EdgeInsets.all(24),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        spacing: 12,
        children: [
          Icon(icone, size: 56, color: Theme.of(context).colorScheme.outline),
          Text(titulo, style: Theme.of(context).textTheme.headlineSmall, textAlign: TextAlign.center),
          Text(explicacao, textAlign: TextAlign.center),
        ],
      ),
    ),
  );
}

/// Dialog for a [ModuloDesligado]; "Abrir Plugins" calls [abrirPlugins] (null: no button).
Future<void> avisarDesligado(BuildContext context, ModuloDesligado m, {VoidCallback? abrirPlugins}) =>
    showDialog<void>(
      context: context,
      builder: (dialogo) => AlertDialog(
        icon: Icon(m.icone),
        title: Text(m.titulo),
        content: Text(m.explicacao),
        actions: [
          TextButton(onPressed: () => Navigator.pop(dialogo), child: const Text('Fechar')),
          if (abrirPlugins != null)
            FilledButton(
              onPressed: () {
                Navigator.pop(dialogo);
                abrirPlugins();
              },
              child: const Text('Abrir Plugins'),
            ),
        ],
      ),
    );
