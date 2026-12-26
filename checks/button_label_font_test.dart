import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

/// Every button label has to be drawn in a face the app carries.
///
/// The glyph-coverage gate asks whether the app's fonts, together, carry every
/// character the app ships. That question cannot fail for this defect: the
/// characters are all covered, by a face the label never uses.
///
/// A `ButtonStyle.textStyle` is applied as the root style for its label, so it
/// does not inherit the theme's `fontFamily`. A bare `TextStyle(fontSize: 18)`
/// there resolves to the default face. Where that default is a Latin-only cut,
/// Arabic in a button label draws as `.notdef` boxes while the ordinary `Text`
/// beside it is correct - and the store screenshot shows a row of squares that
/// reads as a design choice.
///
/// This guard is the second question: not "do the shipped faces carry this
/// character" but "does the style in this widget select a face that carries
/// it". It reads every `ButtonStyle(` and `styleFrom(` in `lib/`, takes each
/// `textStyle:` inside, and requires that style to carry the family the theme
/// names. Three ways count, and a style rooted in the theme's own TextTheme is
/// the commonest of them - flagging that pattern is how an earlier version of
/// this check called 51 of 64 apps wrong.
///
/// Copy this file into an app's `test/` directory and set THE ONE LINE below.
/// It has no app-specific paths or family names: the helper is found by name in
/// `lib/`, and the family is whatever that helper names.

// ───────────────────────────── THE ONE LINE ─────────────────────────────
// What this app has, so a scan that found nothing cannot pass as a clean
// sheet. Two forms, both honest:
//
//   'count:6'                     this app has six button text styles; the
//                                 scan must find at least that many
//   'none:<why>'                  this app has none by design, and here is
//                                 how it builds buttons instead, in words
//
// A zero with a recorded reason passes. A zero with no reason fails. A bare
// 'count:0' is a zero with no reason, so it fails too.
const String buttonStylesInThisApp = 'count:0';
// ────────────────────────────────────────────────────────────────────────

/// True when a `textStyle:` expression carries the family the theme names.
///
/// Three ways, and no others:
///   - it names a `fontFamily` itself;
///   - it is rooted in a TextTheme style, through any `copyWith` chain -
///     `theme.textTheme.titleMedium?.copyWith(...)` is the theme's own style,
///     so it carries the family the theme declares;
///   - it calls a function defined in `lib/` whose body names a family.
///
/// A bare `TextStyle(fontSize: 18)` is none of those: it is the defect.
bool carriesFamily(String expr, List<File> files) {
  if (expr.contains('fontFamily')) return true;
  if (RegExp(r'textTheme\s*\.').hasMatch(expr)) return true;
  final helper = calledHelper(expr);
  return helper != null && helperNamesFamily(helper, files);
}

/// The name of the function the expression calls, when it calls one.
String? calledHelper(String expr) {
  final m = RegExp(
    r'(?:=|:)\s*([A-Za-z_][A-Za-z0-9_]*)\s*\(',
  ).firstMatch(expr);
  final name = m?.group(1);
  if (name == null) return null;
  if (const {'TextStyle', 'const', 'copyWith'}.contains(name)) return null;
  return name;
}

/// True when `name` is defined in `lib/` and its body names a font family.
bool helperNamesFamily(String name, List<File> files) {
  final decl = RegExp('TextStyle\\s+$name\\s*\\(');
  for (final f in files) {
    final src = f.readAsStringSync();
    final m = decl.firstMatch(src);
    if (m == null) continue;
    // Skip the parameter list, then read to the end of the declaration: an
    // expression body ends at the first `;`, a block body at its closing
    // brace. The family is named in the body, not in the signature.
    var depth = 0;
    var j = m.end - 1;
    for (; j < src.length; j++) {
      if (src[j] == '(') {
        depth++;
      } else if (src[j] == ')') {
        depth--;
        if (depth == 0) break;
      }
    }
    var k = j + 1;
    var braces = 0;
    for (; k < src.length && k - m.start < 2000; k++) {
      final c = src[k];
      if (c == '{') {
        braces++;
      } else if (c == '}') {
        braces--;
        if (braces == 0) {
          k++;
          break;
        }
      } else if (c == ';' && braces == 0) {
        k++;
        break;
      }
    }
    return src.substring(m.start, k).contains('fontFamily');
  }
  return false;
}

/// The source span of each `styleFrom(` / `ButtonStyle(` call, parens matched.
List<(int, String)> styleSpans(String src) {
  final spans = <(int, String)>[];
  for (final marker in ['styleFrom(', 'ButtonStyle(']) {
    var i = src.indexOf(marker);
    while (i != -1) {
      var depth = 0;
      var j = i + marker.length - 1;
      for (; j < src.length; j++) {
        if (src[j] == '(') {
          depth++;
        } else if (src[j] == ')') {
          depth--;
          if (depth == 0) break;
        }
      }
      spans.add((i, src.substring(i, j + 1)));
      i = src.indexOf(marker, i + marker.length);
    }
  }
  return spans;
}

/// The `textStyle:` expressions inside a span, each from the keyword to the end
/// of its own argument expression.
List<String> textStyles(String span) {
  final out = <String>[];
  var i = span.indexOf('textStyle:');
  while (i != -1) {
    final open = span.indexOf('(', i);
    var depth = 0;
    var j = open;
    for (; j < span.length; j++) {
      if (span[j] == '(') {
        depth++;
      } else if (span[j] == ')') {
        depth--;
        if (depth == 0) break;
      }
    }
    if (open != -1) out.add(span.substring(i, j + 1));
    i = span.indexOf('textStyle:', i + 1);
  }
  return out;
}

void main() {
  int lineOf(String src, int offset) =>
      '\n'.allMatches(src.substring(0, offset)).length + 1;

  test('the rule, on the cases that define it', () {
    final files = <File>[];
    // The pattern most of the fleet uses: the theme's own style, restyled.
    expect(
      carriesFamily(
        'textStyle: theme.textTheme.titleMedium?.copyWith('
        'fontWeight: FontWeight.w600)',
        files,
      ),
      isTrue,
      reason: 'a TextTheme style carries the family the theme names',
    );
    expect(
      carriesFamily(
        'textStyle: Theme.of(context).textTheme.labelLarge',
        files,
      ),
      isTrue,
    );
    expect(
      carriesFamily(
        "textStyle: const TextStyle(fontFamily: 'Almarai', fontSize: 13)",
        files,
      ),
      isTrue,
    );
    // The defect: a bare style, no family, no root.
    expect(
      carriesFamily(
        'textStyle: const TextStyle(fontSize: 18, fontWeight: '
        'FontWeight.w800)',
        files,
      ),
      isFalse,
      reason: 'a bare TextStyle selects the default face, which is the bug',
    );
  });

  test('every button style selects a face that can draw its label', () {
    final files =
        Directory('lib')
            .listSync(recursive: true)
            .whereType<File>()
            .where((f) => f.path.endsWith('.dart'))
            .toList()
          ..sort((a, b) => a.path.compareTo(b.path));
    expect(files, isNotEmpty, reason: 'no sources found, so nothing was checked');

    var styles = 0;
    final offenders = <String>[];
    for (final file in files) {
      final src = file.readAsStringSync();
      for (final (at, span) in styleSpans(src)) {
        for (final expr in textStyles(span)) {
          styles++;
          if (carriesFamily(expr, files)) continue;
          offenders.add(
            '${file.path}:${lineOf(src, at)} '
            '${expr.replaceAll(RegExp(r'\s+'), ' ').trim()}',
          );
        }
      }
    }

    // The count guard. A scan that matched nothing must not pass as a clean
    // sheet, so the app declares what it has: a number, or an explicit "none
    // by design" with the reason. A zero with no reason is a failure, not a
    // clean sheet.
    final declared = buttonStylesInThisApp.trim();
    if (declared.startsWith('none:')) {
      final why = declared.substring('none:'.length).trim();
      expect(
        why.length,
        greaterThan(20),
        reason: 'the "none" form has to say how this app builds buttons; '
            '"$declared" does not',
      );
      expect(
        styles,
        0,
        reason: 'this app records that it has no button text styles by design '
            '($why), but the scan found $styles',
      );
    } else {
      final m = RegExp(r'^count:(\d+)$').firstMatch(declared);
      expect(
        m,
        isNotNull,
        reason: 'buttonStylesInThisApp must be "count:<n>" or "none:<why>", '
            'not "$declared"',
      );
      final floor = int.parse(m!.group(1)!);
      expect(
        floor,
        greaterThan(0),
        reason: 'a declared count of 0 is a zero with no reason: use '
            '"none:<why>" if this app really has no button text styles',
      );
      expect(
        styles,
        greaterThanOrEqualTo(floor),
        reason: 'this app declares $floor button text styles and the scan '
            'found $styles, so it looked at less than the app has',
      );
    }

    expect(
      offenders.toSet(),
      isEmpty,
      reason:
          'these button label styles select the default face, which is not the '
          'family the theme names, so a label in a script that face lacks draws '
          'as boxes:\n${offenders.toSet().join('\n')}',
    );
  });
}
