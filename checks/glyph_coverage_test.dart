import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';

/// Every character the app can draw has to exist in one of the fonts it ships.
///
/// A missing glyph is not a typo a reader can spot in review: it draws an empty
/// box (`.notdef`) and, in a screenshot, looks like a design choice. This guard
/// exists because one shipped: a U+2190 arrow used to join two cards in a saved
/// first-then pair, which neither font family carried.
///
/// The check is mechanical. Parse the `cmap` table of every font the theme
/// draws with, collect every string the app ships, and fail on any character no
/// font can draw, naming the file and the code point.
///
/// Copy this file into an app's `test/` directory. It has no app-specific
/// paths: it discovers the fonts from `pubspec.yaml`, the families from the
/// theme in `lib/`, the strings from the ARB files, the bundled JSON and the
/// code itself. Store copy is deliberately not read: fastlane metadata and
/// store/listing.md are drawn by the store in the store's own fonts, so a
/// character there says nothing about what the app can draw.
void main() {
  final fonts = _declaredFonts();
  if (fonts.isEmpty) {
    // No fonts declared means the app draws with the platform family: Roboto on
    // Android, San Francisco on iOS. Neither is in the repository, so there is no
    // cmap here to parse and nothing this check can say about a character.
    // Skipped rather than failed: twelve of the eighty callers declare no fonts,
    // and reding them would be a red about the guard, not about the app.
    test(
      'every shipped string is drawable in the fonts the app ships',
      () {},
      skip:
          'no fonts declared in pubspec.yaml: this app draws with the '
          'platform fonts, which are not in the repository and cannot be '
          'parsed',
    );
    return;
  }
  final families = _themeFamilies(fonts);
  if (families.isEmpty) {
    // Fonts are declared but the theme never names one, so the app still draws
    // with the platform family. A declared-but-unused font cannot save a
    // character from .notdef and cannot be the reason to fail either.
    test(
      'every shipped string is drawable in the fonts the app ships',
      () {},
      skip:
          'fonts are declared in pubspec.yaml but no fontFamily in lib/ '
          'names one, so this app draws with the platform fonts',
    );
    return;
  }
  // A character is drawable only when one whole family carries it in every
  // weight, because that is how Flutter resolves it: it picks the weight file
  // first and only then falls back to the next family. A glyph that lives in
  // one weight of one declared-but-unused family draws nothing.
  final perFamily = <String, Map<String, Set<int>>>{
    for (final family in families)
      family: {for (final file in fonts[family]!) file: _readCoverage(file)},
  };
  final drawable = <int>{
    for (final entry in perFamily.entries)
      for (final rune in _wholeFamily(entry.value)) rune,
  };

  test('the cmap parser finds real glyphs', () {
    // A parser that silently returned nothing would pass every check below, so
    // it is held to characters the fonts certainly carry, and to one no text
    // font carries.
    // No isNotEmpty assertions here: an app with no fonts, or with fonts its
    // theme never names, has already been skipped above, because its text is
    // drawn by the platform family. Reaching this test means the app draws with
    // fonts it ships, which is the only case where a cmap decides anything.
    // One family carrying "A" is enough to prove the parser reads real cmap
    // ranges. Requiring it of every family was wrong: an app that also names a
    // script face - a Quranic KFGQPC font, a Nastaliq, a Bengali - fails here
    // for the font doing its job. nooraniqaida reds on "KFGQPCDouri cannot draw
    // A" for exactly that reason, while the test that matters below passes.
    expect(
      perFamily.values.any((files) => _wholeFamily(files).contains(0x41)),
      isTrue,
      reason:
          'no declared family can draw "A", so the cmap parser is not '
          'reading real ranges',
    );
    // The two assertions that used to sit here required Arabic alef and the euro
    // sign in every app's fonts. That tests the font, not the app: an app whose
    // custom font is Latin-only failed on a character it never draws, and a guard
    // that reds an app for something the app does not do teaches people the guard
    // is noise. The test below is the one that matters - every character the app
    // actually ships has to be drawable in the family it actually draws with - and
    // "A" above already proves the parser reads a real cmap.
    expect(
      drawable,
      isNot(contains(0x10FFFD)),
      reason:
          'a private-use plane character was reported as covered, so the '
          'parser is not reading real ranges',
    );
  });

  test('every shipped string is drawable in the fonts the app ships', () {
    final missing = <String, Set<int>>{};

    void check(String source, String text) {
      for (final rune in text.runes) {
        if (rune < 0x20 || rune == 0x0A || rune == 0x09) continue;
        if (_isFormat(rune)) continue;
        if (_platformDraws.contains(rune)) continue;
        if (_isEmojiPresentation(rune)) continue;
        if (drawable.contains(rune)) continue;
        missing.putIfAbsent(source, () => <int>{}).add(rune);
      }
    }

    // Localizations: every ARB the app ships, every locale.
    final l10n = Directory('lib/l10n');
    if (l10n.existsSync()) {
      for (final file
          in l10n
              .listSync(recursive: true)
              .whereType<File>()
              .where((f) => f.path.endsWith('.arb'))) {
        final map = jsonDecode(file.readAsStringSync()) as Map<String, dynamic>;
        map.forEach((key, value) {
          if (key.startsWith('@') || value is! String) return;
          check('${file.path}: $key', value);
        });
      }
    }

    // Bundled content: every string value in every JSON under assets/, whatever
    // the app calls its cards, questions, routines or lessons.
    final assets = Directory('assets');
    if (assets.existsSync()) {
      for (final file
          in assets
              .listSync(recursive: true)
              .whereType<File>()
              .where((f) => f.path.endsWith('.json'))) {
        final data = jsonDecode(file.readAsStringSync());
        _walkStrings(data, (path, text) => check('${file.path}$path', text));
      }
    }

    // Code: any non-ASCII character outside a comment is drawn somewhere, and a
    // separator chosen in code is exactly how the arrow got in.
    for (final file
        in Directory('lib')
            .listSync(recursive: true)
            .whereType<File>()
            .where((f) => f.path.endsWith('.dart'))) {
      check(file.path, _codeWithoutComments(file.readAsStringSync()));
    }

    expect(
      missing,
      isEmpty,
      reason:
          'these strings use characters no shipped font can draw:\n'
          '${missing.entries.map((e) => '  ${e.key}: ${_codePoints(e.value)}').join('\n')}',
    );
  });
}

/// Characters the platform font draws when the app's own fonts do not.
///
/// Flutter falls back to the system font for a glyph the app's fonts lack, and
/// Android (Roboto plus the Noto fallbacks) and iOS (San Francisco) both carry
/// everything below. An app that ships a Latin-only face and writes Turkish
/// would otherwise be red for a character every phone draws.
///
/// The guard's question is whether a reader sees a box, not whether the app's
/// font files are complete. Everything outside this set still fails - which is
/// the case this guard was written for, an arrow that shipped as a box.
///
/// Left out on purpose, because the fallback cannot be vouched for without a
/// device: arrows (U+2190, U+2192 - the founding defect is an arrow), the
/// superscript and subscript blocks (U+2070-207F, U+2080-208F), the maths
/// operators U+221A U+2229 U+222A U+2282 U+2248 U+21D2, Latin Extended
/// Additional (U+1E0D U+1E25 U+1E63 U+1E6D U+1E93), the modifier letters
/// U+02BE U+02BF, U+1D50 and U+FF3F. An exemption that cannot be defended is
/// worse than a red somebody has to look at.
const Set<int> _platformDraws = {
  // Latin Extended-A: the macron vowels a transliteration writes.
  0x0101, 0x0113, 0x012B, 0x014D, 0x016B,
  // Turkish.
  0x011E, 0x011F, 0x0130, 0x0131, 0x015E, 0x015F,
  // Greek and Cyrillic: both platforms ship these scripts.
  0x03C0, 0x0435,
  // Symbols both platforms draw.
  0x2260, 0x2713, 0x2717,
};

String _codePoints(Set<int> runes) {
  final sorted = runes.toList()..sort();
  return sorted
      .map((c) => 'U+${c.toRadixString(16).toUpperCase().padLeft(4, '0')}')
      .join(' ');
}

/// Every string value in a decoded JSON document, with a path for the report.
void _walkStrings(
  Object? node,
  void Function(String path, String text) visit, [
  String path = '',
]) {
  if (node is String) {
    visit(path, node);
  } else if (node is List) {
    for (var i = 0; i < node.length; i++) {
      _walkStrings(node[i], visit, '$path[$i]');
    }
  } else if (node is Map) {
    node.forEach((key, value) => _walkStrings(value, visit, '$path.$key'));
  }
}

/// The text families in pubspec.yaml, with their files. Icons come from the
/// Material font and are addressed by icon name, not by character, so they are
/// not part of this check.
Map<String, List<String>> _declaredFonts() {
  final out = <String, List<String>>{};
  String? family;
  for (final line in File('pubspec.yaml').readAsLinesSync()) {
    final trimmed = line.trim();
    if (trimmed.startsWith('- family:')) {
      family = trimmed.split(':').last.trim();
      out[family] = <String>[];
    } else if (family != null && trimmed.startsWith('- asset:')) {
      out[family]!.add(trimmed.split(':').last.trim());
    }
  }
  out.removeWhere((_, files) => files.isEmpty);
  return out;
}

/// Blanks out comments so a character in a comment is not mistaken for one the
/// app draws. A line holding a URL is left alone: `//` inside a string is not a
/// comment, and cutting there could hide the rest of the line.
String _codeWithoutComments(String source) {
  final withoutBlocks = source.replaceAll(RegExp(r'/\*[\s\S]*?\*/'), ' ');
  return withoutBlocks
      .split('\n')
      .map(
        (line) => line.contains('://') || !line.contains('//')
            ? line
            : line.substring(0, line.indexOf('//')),
      )
      .join('\n');
}

/// The families the app's theme actually draws with: `fontFamily` plus
/// `fontFamilyFallback`, wherever they are written under lib/. Families declared
/// in pubspec but never named by the theme are not part of the fallback chain,
/// so their glyphs do not save a character from .notdef.
List<String> _themeFamilies(Map<String, List<String>> fonts) {
  final names = <String>{};
  for (final file
      in Directory('lib')
          .listSync(recursive: true)
          .whereType<File>()
          .where((f) => f.path.endsWith('.dart'))) {
    final source = _codeWithoutComments(file.readAsStringSync());
    for (final match in RegExp(
      r"fontFamily(?:Fallback)?:\s*[^;\n]*",
    ).allMatches(source)) {
      for (final quoted
          // A family name may contain a space - "Noto Sans" is the commonest
          // family in this fleet - and a regex that only accepted word
          // characters silently dropped it from the set of families the app
          // draws with. islamicquiz then looked like an app whose only face was
          // the Arabic one, and eleven Latin-Extended characters it draws in
          // Noto Sans were reported as undrawable.
          in RegExp(r"'([^']+)'").allMatches(match.group(0)!)) {
        names.add(quoted.group(1)!);
      }
      // A theme may name its family through a variable - `fontFamily: family`
      // with `final family = lang == 'ar' ? 'Almarai' : null` above it. Reading
      // only literals made those trees look like apps that name no family at
      // all, and a tree this test cannot see is a tree that passes: the skip
      // below is right for an app that draws with the platform fonts and wrong
      // for one that draws with a face it ships. Follow the identifier to its
      // assignment in the same file. Over-collecting is harmless - the last
      // line keeps only names pubspec actually declares.
      final value = match
          .group(0)!
          .substring(match.group(0)!.indexOf(':') + 1)
          .replaceAll(RegExp(r',\s*$'), '')
          .trim();
      final bare = RegExp(r'^([A-Za-z_]\w*)$').firstMatch(value);
      if (bare != null) {
        final assign = RegExp(
          r'\b' + RegExp.escape(bare.group(1)!) + r'\s*=\s*[^;]*',
        );
        for (final a in assign.allMatches(source)) {
          for (final quoted in RegExp(r"'([^']+)'").allMatches(a.group(0)!)) {
            names.add(quoted.group(1)!);
          }
        }
      }
    }
  }
  return names.where(fonts.containsKey).toList()..sort();
}

/// The characters every weight of a family carries.
Set<int> _wholeFamily(Map<String, Set<int>> files) {
  Set<int>? common;
  for (final set in files.values) {
    common = common == null ? {...set} : common.intersection(set);
  }
  return common ?? <int>{};
}

/// Emoji and pictographs, the ones that are emoji by default.
///
/// A character with Emoji_Presentation=Yes is drawn by the platform's emoji
/// font on every phone and by no text font anywhere, so the app's own font
/// lacking it says nothing about what a reader sees. `_platformDraws` listed
/// three symbols of this kind by hand (U+2713, U+2717, U+2260) and the paid and
/// unpaid markers U+2705 and U+2B1C reddened an app for the same reason, which
/// is how this predicate came to exist: the rule was written here as a comment
/// and never as code, so the comment hid the omission.
///
/// The set is Unicode's Emoji_Presentation=Yes ranges and nothing wider. A
/// character that is emoji only when followed by U+FE0F stays out, because
/// without the selector it is drawn as text and the app's font has to carry it.
/// That keeps the arrow (U+2190) failing: it is the defect this guard was
/// written for, and an exemption that swallowed it would be worse than the red.
const List<List<int>> _emojiPresentation = [
  [0x231A, 0x231B],
  [0x23E9, 0x23EC],
  [0x23F0, 0x23F0],
  [0x23F3, 0x23F3],
  [0x25FD, 0x25FE],
  [0x2614, 0x2615],
  [0x2648, 0x2653],
  [0x267F, 0x267F],
  [0x2693, 0x2693],
  [0x26A1, 0x26A1],
  [0x26AA, 0x26AB],
  [0x26BD, 0x26BE],
  [0x26C4, 0x26C5],
  [0x26CE, 0x26CE],
  [0x26D4, 0x26D4],
  [0x26EA, 0x26EA],
  [0x26F2, 0x26F3],
  [0x26F5, 0x26F5],
  [0x26FA, 0x26FA],
  [0x26FD, 0x26FD],
  [0x2705, 0x2705],
  [0x270A, 0x270B],
  [0x2728, 0x2728],
  [0x274C, 0x274C],
  [0x274E, 0x274E],
  [0x2753, 0x2755],
  [0x2757, 0x2757],
  [0x2795, 0x2797],
  [0x27B0, 0x27B0],
  [0x27BF, 0x27BF],
  [0x2B1B, 0x2B1C],
  [0x2B50, 0x2B50],
  [0x2B55, 0x2B55],
  [0x1F004, 0x1F004],
  [0x1F0CF, 0x1F0CF],
  [0x1F18E, 0x1F18E],
  [0x1F191, 0x1F19A],
  [0x1F1E6, 0x1F1FF],
  [0x1F201, 0x1F201],
  [0x1F21A, 0x1F21A],
  [0x1F22F, 0x1F22F],
  [0x1F232, 0x1F236],
  [0x1F238, 0x1F23A],
  [0x1F250, 0x1F251],
  [0x1F300, 0x1F320],
  [0x1F32D, 0x1F335],
  [0x1F337, 0x1F37C],
  [0x1F37E, 0x1F393],
  [0x1F3A0, 0x1F3CA],
  [0x1F3CF, 0x1F3D3],
  [0x1F3E0, 0x1F3F0],
  [0x1F3F4, 0x1F3F4],
  [0x1F3F8, 0x1F43E],
  [0x1F440, 0x1F440],
  [0x1F442, 0x1F4FC],
  [0x1F4FF, 0x1F53D],
  [0x1F54B, 0x1F54E],
  [0x1F550, 0x1F567],
  [0x1F57A, 0x1F57A],
  [0x1F595, 0x1F596],
  [0x1F5A4, 0x1F5A4],
  [0x1F5FB, 0x1F64F],
  [0x1F680, 0x1F6C5],
  [0x1F6CC, 0x1F6CC],
  [0x1F6D0, 0x1F6D2],
  [0x1F6D5, 0x1F6D7],
  [0x1F6DC, 0x1F6DF],
  [0x1F6EB, 0x1F6EC],
  [0x1F6F4, 0x1F6FC],
  [0x1F7E0, 0x1F7EB],
  [0x1F7F0, 0x1F7F0],
  [0x1F90C, 0x1F93A],
  [0x1F93C, 0x1F945],
  [0x1F947, 0x1F9FF],
  [0x1FA70, 0x1FA7C],
  [0x1FA80, 0x1FA88],
  [0x1FA90, 0x1FABD],
  [0x1FABF, 0x1FAC5],
  [0x1FACE, 0x1FADB],
  [0x1FAE0, 0x1FAE8],
  [0x1FAF0, 0x1FAF8],
];

bool _isEmojiPresentation(int rune) {
  for (final range in _emojiPresentation) {
    if (rune >= range[0] && rune <= range[1]) return true;
  }
  return false;
}

/// Format characters: no width, nothing drawn, so a font without a glyph for
/// one is not a defect. An Arabic right-to-left mark (U+200F) keeping a formula
/// in reading order was reported as a missing glyph, which sends a reader
/// looking for a broken character that was never drawn.
bool _isFormat(int rune) =>
    (rune >= 0x200B && rune <= 0x200F) ||
    (rune >= 0x202A && rune <= 0x202E) ||
    (rune >= 0x2060 && rune <= 0x2064) ||
    (rune >= 0x2066 && rune <= 0x2069) ||
    (rune >= 0xFE00 && rune <= 0xFE0F) ||
    rune == 0xFEFF;

/// The code points a font maps to a real glyph, from its `cmap` table.
Set<int> _readCoverage(String path) {
  final bytes = File(path).readAsBytesSync();
  final data = ByteData.sublistView(bytes);
  final tables = data.getUint16(4);
  int? cmap;
  for (var i = 0; i < tables; i++) {
    final at = 12 + i * 16;
    final tag = String.fromCharCodes(bytes.sublist(at, at + 4));
    if (tag == 'cmap') {
      cmap = data.getUint32(at + 8);
      break;
    }
  }
  if (cmap == null) throw StateError('$path has no cmap table');

  final subtables = <int, int>{};
  final count = data.getUint16(cmap + 2);
  for (var i = 0; i < count; i++) {
    final at = cmap + 4 + i * 8;
    final key = (data.getUint16(at) << 16) | data.getUint16(at + 2);
    subtables[key] = cmap + data.getUint32(at + 4);
  }
  // The full Unicode tables first, then the BMP ones, then anything.
  const preferred = [
    0x0003000A,
    0x00000004,
    0x00000006,
    0x00030001,
    0x00000003,
  ];
  final order = [
    ...preferred.where(subtables.containsKey),
    ...subtables.keys.where((k) => !preferred.contains(k)),
  ];

  final covered = <int>{};
  for (final key in order) {
    final at = subtables[key]!;
    switch (data.getUint16(at)) {
      case 0:
        for (var c = 0; c < 256; c++) {
          if (data.getUint8(at + 6 + c) != 0) covered.add(c);
        }
      case 4:
        _format4(data, at, covered);
      case 6:
        final first = data.getUint16(at + 6);
        final entries = data.getUint16(at + 8);
        for (var i = 0; i < entries; i++) {
          if (data.getUint16(at + 10 + i * 2) != 0) covered.add(first + i);
        }
      case 12:
        final groups = data.getUint32(at + 12);
        for (var i = 0; i < groups; i++) {
          final g = at + 16 + i * 12;
          final start = data.getUint32(g);
          final end = data.getUint32(g + 4);
          final glyph = data.getUint32(g + 8);
          if (glyph == 0) continue;
          for (var c = start; c <= end; c++) {
            covered.add(c);
          }
        }
      default:
        break;
    }
  }
  return covered;
}

void _format4(ByteData data, int at, Set<int> covered) {
  final segments = data.getUint16(at + 6) ~/ 2;
  final endsAt = at + 14;
  final startsAt = endsAt + segments * 2 + 2;
  final deltasAt = startsAt + segments * 2;
  final rangesAt = deltasAt + segments * 2;
  for (var i = 0; i < segments; i++) {
    final end = data.getUint16(endsAt + i * 2);
    final start = data.getUint16(startsAt + i * 2);
    final delta = data.getUint16(deltasAt + i * 2);
    final rangeOffset = data.getUint16(rangesAt + i * 2);
    if (start == 0xFFFF && end == 0xFFFF) continue;
    for (var c = start; c <= end && c != 0xFFFF; c++) {
      int glyph;
      if (rangeOffset == 0) {
        glyph = (c + delta) & 0xFFFF;
      } else {
        final index = rangesAt + i * 2 + rangeOffset + (c - start) * 2;
        if (index + 1 >= data.lengthInBytes) continue;
        glyph = data.getUint16(index);
        if (glyph != 0) glyph = (glyph + delta) & 0xFFFF;
      }
      if (glyph != 0) covered.add(c);
    }
  }
}
