// Fim das peças EffectCraft: põe o conteúdo na comp "Peça" com a saída (o núcleo faz a saída, como o kit) e mede,
// nos instantes pedidos, o texto visível fora da área segura (o portão lê as linhas "estouro ...").
var _peca = app.project.items.addComp("Peça", W, H, 1, DUR, FPS);
var _lc = _peca.layers.add(CONTEUDO);
_lc.name = "Conteúdo (saída da peça)";
var _o = tr(_lc, "Opacity");
_o.setValueAtTime(FIM, 100);
_o.setValueAtTime(Math.min(DUR, FIM + 0.4), 0);
desfoque(_lc, [[FIM, 0], [Math.min(DUR, FIM + 0.4), 6]]).name = "Desfoque de saída";

function _posComp(l, t) {
  var p = tr(l, "Position").valueAtTime(t, false), x = p[0], y = p[1];
  for (var q = l.parent; q; q = q.parent) {
    var pp = tr(q, "Position").valueAtTime(t, false), aa = tr(q, "Anchor Point").valueAtTime(t, false);
    x += pp[0] - aa[0]; y += pp[1] - aa[1];
  }
  return [x, y];
}
// Also checks two relations the reviewers kept rejecting (MoVer-style predicates, measured instead of guessed):
// two visible texts overlapping ("sobrepoe A | B") and a literal {{placeholder}} left on screen ("marcador A").
var _m = (DADOS.area || 0.03) * Math.min(W, H), _inst = DADOS.instantes || [], _fora = {}, _sob = {}, _marc = {};
function _overlaps(a, b) {
  var w = Math.min(a[2], b[2]) - Math.max(a[0], b[0]), h = Math.min(a[3], b[3]) - Math.max(a[1], b[1]);
  if (w <= 0 || h <= 0) return false;
  var menor = Math.min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]));
  return w * h > 0.15 * menor;  // touching edges and descenders are fine; a real collision covers part of a text
}
function _caixa(l, t) {  // box of the layer in comp pixels at t, or null when invisible/empty
  if (tr(l, "Opacity").valueAtTime(t, false) < 5) return null;
  var r = l.sourceRectAtTime(t, false);
  if (!r.width || !r.height) return null;
  var p = _posComp(l, t), a = tr(l, "Anchor Point").valueAtTime(t, false), s = tr(l, "Scale").valueAtTime(t, false);
  var x0 = p[0] + (r.left - a[0]) * s[0] / 100, y0 = p[1] + (r.top - a[1]) * s[1] / 100;
  return [x0, y0, x0 + r.width * s[0] / 100, y0 + r.height * s[1] / 100];
}
// items of a `repetir` (shapes named "<base> <n>") must not cover each other: a grid of rings squeezed into
// narrow cells stacks them ("colide <base>")
var _col = {};
for (var _k = 0; _k < _inst.length; _k++) {
  var _t = _inst[_k], _caixas = [], _itens = {};
  for (var _i = 1; _i <= CONTEUDO.numLayers; _i++) {
    var _l = CONTEUDO.layer(_i);
    var _texto = _l.property("Source Text");
    var _mi = _texto ? null : /^(.*) \d+$/.exec(_l.name);
    if (!_texto && !_mi) continue;
    var _b = _caixa(_l, _t);
    if (!_b) continue;
    if (_mi) {
      var _lst = _itens[_mi[1]] || (_itens[_mi[1]] = []);
      for (var _j = 0; _j < _lst.length && !_col[_mi[1]]; _j++) {
        if (_overlaps(_lst[_j], _b)) _col[_mi[1]] = 1;
      }
      _lst.push(_b);
      continue;
    }
    if (_b[0] < _m || _b[1] < _m || _b[2] > W - _m || _b[3] > H - _m) _fora[_l.name] = 1;
    var _st = _texto.valueAtTime(_t, false);
    var _tx = (_st && _st.text !== undefined) ? _st.text : String(_st);
    if (String(_tx).indexOf("{{") >= 0) _marc[_l.name] = 1;
    for (var _j = 0; _j < _caixas.length; _j++) {
      if (_overlaps(_caixas[_j].r, _b)) _sob[_caixas[_j].n + " | " + _l.name] = 1;
    }
    _caixas.push({n: _l.name, r: _b});
  }
}
for (var _n in _fora) writeLn("estouro " + _n);
for (var _n in _sob) writeLn("sobrepoe " + _n);
for (var _n in _marc) writeLn("marcador " + _n);
for (var _n in _col) writeLn("colide " + _n);
writeLn("ok " + CONTEUDO.numLayers + " camadas");
