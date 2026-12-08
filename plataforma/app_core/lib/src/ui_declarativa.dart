import 'package:flutter/material.dart';

import 'api.dart';
import 'modulo.dart';

/// UI declarativa (ARCHITECTURE §9.1): um plugin da comunidade não manda código Dart; manda uma
/// árvore JSON que este renderizador desenha com os widgets do app. A tela começa em
/// `GET /api/p/<id>/ui`; um botão chama outra rota do plugin, e a resposta troca a árvore (`ui`)
/// ou mostra uma mensagem (`mensagem`).
///
/// Nós (`tipo`): coluna, linha, cartao (`filhos`); titulo, texto (`texto`); campo (`nome`,
/// `rotulo`, `valor`, `multilinha`); botao (`rotulo`, `acao`: {`metodo`, `caminho`, `enviar`});
/// lista (`itens`: [{`titulo`, `subtitulo`}]); divisor; espaco.
class TelaDeclarativa extends StatefulWidget {
  const TelaDeclarativa({super.key, required this.api, required this.pluginId});

  final ApiCliente api;
  final String pluginId;

  @override
  State<TelaDeclarativa> createState() => _TelaDeclarativaState();
}

class _TelaDeclarativaState extends State<TelaDeclarativa> {
  Map<String, dynamic>? _arvore;
  String? _erro;
  bool _ocupado = false;
  final Map<String, TextEditingController> _campos = {};

  String get _base => '/api/p/${widget.pluginId}';

  @override
  void initState() {
    super.initState();
    _chamar(const {'metodo': 'GET', 'caminho': '/ui'});
  }

  @override
  void dispose() {
    for (final campo in _campos.values) {
      campo.dispose();
    }
    super.dispose();
  }

  Future<void> _chamar(Map<String, dynamic> acao) async {
    final metodo = (acao['metodo'] ?? 'GET').toString().toUpperCase();
    final caminho = (acao['caminho'] ?? '/').toString();
    if (!caminho.startsWith('/') || caminho.contains('..')) return;
    final valores = <String, String>{};
    for (final nome in (acao['enviar'] as List? ?? const [])) {
      valores['$nome'] = _campos['$nome']?.text ?? '';
    }
    setState(() => _ocupado = true);
    try {
      final dynamic resposta;
      if (metodo == 'POST') {
        resposta = await widget.api.post('$_base$caminho', valores);
      } else {
        final query = Uri(queryParameters: valores.isEmpty ? null : valores).query;
        resposta = await widget.api.get(query.isEmpty ? '$_base$caminho' : '$_base$caminho?$query');
      }
      if (!mounted) return;
      _aplicar(resposta);
    } on ApiErro catch (e) {
      if (mounted) setState(() => _erro = e.mensagem);
    } finally {
      if (mounted) setState(() => _ocupado = false);
    }
  }

  void _aplicar(dynamic resposta) {
    if (resposta is! Map) return;
    final ui = resposta['ui'];
    if (ui is Map<String, dynamic>) {
      setState(() {
        _arvore = ui;
        _erro = null;
      });
    } else if (_arvore == null && resposta['tipo'] != null) {
      setState(() => _arvore = Map<String, dynamic>.from(resposta));
    }
    final mensagem = resposta['mensagem'];
    if (mensagem != null) {
      ScaffoldMessenger.maybeOf(context)?.showSnackBar(SnackBar(content: Text('$mensagem')));
    }
  }

  TextEditingController _campo(Map<String, dynamic> no) {
    final nome = '${no['nome']}';
    return _campos.putIfAbsent(nome, () => TextEditingController(text: '${no['valor'] ?? ''}'));
  }

  @override
  Widget build(BuildContext context) {
    final arvore = _arvore;
    return Stack(
      children: [
        if (arvore == null && _erro == null)
          const Center(child: CircularProgressIndicator())
        else
          ListView(
            padding: const EdgeInsets.all(16),
            children: [
              if (_erro != null)
                Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: Text(_erro!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
                ),
              if (arvore != null) _no(context, arvore),
            ],
          ),
        if (_ocupado && arvore != null) const LinearProgressIndicator(),
      ],
    );
  }

  List<Widget> _filhos(BuildContext context, Map<String, dynamic> no) {
    final filhos = <Widget>[];
    for (final filho in (no['filhos'] as List? ?? const [])) {
      if (filho is Map<String, dynamic>) filhos.add(_no(context, filho));
    }
    return filhos;
  }

  Widget _no(BuildContext context, Map<String, dynamic> no) {
    final tema = Theme.of(context).textTheme;
    switch (no['tipo']) {
      case 'coluna':
        return Column(crossAxisAlignment: CrossAxisAlignment.stretch, spacing: 12, children: _filhos(context, no));
      case 'linha':
        return Wrap(spacing: 12, runSpacing: 12, children: _filhos(context, no));
      case 'cartao':
        return Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, spacing: 12, children: _filhos(context, no)),
          ),
        );
      case 'titulo':
        return Text('${no['texto'] ?? ''}', style: tema.titleLarge);
      case 'texto':
        return SelectableText('${no['texto'] ?? ''}', style: tema.bodyMedium);
      case 'campo':
        final multilinha = no['multilinha'] == true;
        return TextField(
          controller: _campo(no),
          minLines: multilinha ? 3 : 1,
          maxLines: multilinha ? 8 : 1,
          decoration: InputDecoration(labelText: '${no['rotulo'] ?? no['nome'] ?? ''}'),
        );
      case 'botao':
        final acao = no['acao'];
        return Align(
          alignment: Alignment.centerLeft,
          child: FilledButton(
            onPressed: _ocupado || acao is! Map<String, dynamic> ? null : () => _chamar(acao),
            child: Text('${no['rotulo'] ?? 'OK'}'),
          ),
        );
      case 'lista':
        return Column(children: _itens(no));
      case 'divisor':
        return const Divider();
      case 'espaco':
        return const SizedBox(height: 16);
    }
    return Text('[${no['tipo']}]', style: tema.bodySmall);
  }

  List<Widget> _itens(Map<String, dynamic> no) {
    final itens = <Widget>[];
    for (final item in (no['itens'] as List? ?? const [])) {
      if (item is! Map) continue;
      final subtitulo = item['subtitulo'];
      itens.add(
        ListTile(
          title: Text('${item['titulo'] ?? ''}'),
          subtitle: subtitulo == null ? null : Text('$subtitulo'),
        ),
      );
    }
    return itens;
  }
}

/// Módulo da navegação de um plugin da comunidade: a tela é a [TelaDeclarativa].
class ModuloDeclarativo extends Modulo {
  const ModuloDeclarativo({required this.api, required this.id, required this.nome, this.descricao = ''});

  final ApiCliente api;

  @override
  final String id;
  @override
  final String nome;
  @override
  final String descricao;

  @override
  IconData get icone => Icons.extension_outlined;

  @override
  double? get larguraMaxima => 900;

  @override
  Widget construir(BuildContext context) => TelaDeclarativa(api: api, pluginId: id);
}
