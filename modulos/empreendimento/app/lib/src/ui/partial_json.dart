import 'dart:convert';

/// Reads a JSON answer that is still arriving token by token (the LLM's `call.partial`): closes the open
/// string, drops a dangling key or comma and closes the open brackets, so the screen can draw what has
/// already been decided. Returns null while nothing is readable.
Object? parsePartialJson(String text) {
  final start = _firstBracket(text);
  if (start < 0) return null;
  var body = text.substring(start);
  for (var attempt = 0; attempt < 6 && body.isNotEmpty; attempt++) {
    final closed = _close(body);
    try {
      return jsonDecode(closed);
    } on FormatException {
      body = _dropLastToken(body);
    }
  }
  return null;
}

int _firstBracket(String text) {
  final brace = text.indexOf('{');
  final bracket = text.indexOf('[');
  if (brace < 0) return bracket;
  if (bracket < 0) return brace;
  return brace < bracket ? brace : bracket;
}

/// Appends what is missing to make [body] a complete document.
String _close(String body) {
  final stack = <String>[];
  var inString = false;
  var escaped = false;
  for (var i = 0; i < body.length; i++) {
    final char = body[i];
    if (inString) {
      if (escaped) {
        escaped = false;
      } else if (char == r'\') {
        escaped = true;
      } else if (char == '"') {
        inString = false;
      }
      continue;
    }
    if (char == '"') {
      inString = true;
    } else if (char == '{') {
      stack.add('}');
    } else if (char == '[') {
      stack.add(']');
    } else if (char == '}' || char == ']') {
      if (stack.isNotEmpty) stack.removeLast();
    }
  }
  final out = StringBuffer(body);
  if (escaped) out.write(r'\');
  if (inString) out.write('"');
  var text = _trimDangling(out.toString());
  for (var i = stack.length - 1; i >= 0; i--) {
    text += stack[i];
  }
  return text;
}

/// Removes a trailing comma, colon or key without value (`"title":` or `"ti"`), which cannot be closed.
String _trimDangling(String text) {
  var result = text.trimRight();
  if (result.endsWith(',')) result = result.substring(0, result.length - 1);
  if (result.endsWith(':')) result = _withoutLastKey(result.substring(0, result.length - 1));
  return result;
}

String _withoutLastKey(String text) {
  final trimmed = text.trimRight();
  if (!trimmed.endsWith('"')) return trimmed;
  final open = trimmed.lastIndexOf('"', trimmed.length - 2);
  if (open < 0) return trimmed;
  var result = trimmed.substring(0, open).trimRight();
  if (result.endsWith(',')) result = result.substring(0, result.length - 1);
  return result;
}

/// Fallback when the closed text still fails (a number or literal cut in half): back to the last separator.
String _dropLastToken(String body) {
  var cut = body.length - 1;
  while (cut > 0 && !',{['.contains(body[cut])) {
    cut--;
  }
  if (cut <= 0) return '';
  return body.substring(0, body[cut] == ',' ? cut : cut + 1);
}
