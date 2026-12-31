// One file, copied into every app repo, and the same file everywhere.
//
// THE DEFECT THIS EXISTS FOR. On 2026-12-14 awscloudpractitioner's shipping
// feature graphic still said 1,107 questions against a bank of 1,247. The
// generator's own output was current; nothing had copied it to the path the
// store uploads. No text gate can see paint, so the claim survived every check
// the repo had. The same shape covers a screenshot: a stale frame, a half-run
// capture or a frame whose number moved reaches a store page with only a person
// looking. This reads the bytes the store uploads and compares them.
//
// ADOPTION. Copy this file to test/art_manifest_test.dart and edit the single
// line marked THE ONE LINE below. Nothing else in this file changes.
//
// THE SHIPPING SET is the one .github/scripts/art_manifest.py writes, so the
// check and the writer cannot disagree about what ships: every png/jpg/jpeg/webp
// under store/, fastlane/screenshots/, fastlane/metadata/ and
// .github/store-icons/, outside assets/, android/, ios/, test/ and
// integration_test/. The manifest names the paths, so a repo with one locale and
// a repo with three use this same file.
//
// WHAT IT REFUSES
//   - a shipping graphic whose sha256 is not what the manifest recorded: the art
//     changed without the writer, or a stale copy was left behind
//   - a graphic the store uploads that the manifest does not name: it can change
//     with nothing going red, which is the defect, not a technicality
//   - a graphic that paints a count this app's own bank does not support
//   - a manifest line that is missing from disk, empty, or malformed
//   - and it pins the sha256 helper to the published value for "abc", because a
//     hash function that is quietly wrong would pass every comparison above
//
// WHAT IT CANNOT DO. It reads bytes; it cannot tell whether they are good art,
// and it cannot see a claim painted as an image rather than as text - that is
// the count-claims gate's job, and the two are complements. It also cannot see
// a graphic that was never committed: an empty store/ directory is a repo with
// nothing to compare, and it says so by name rather than reporting clean.
//
// IT NEVER WRITES. Every read here is a read. The one place it writes anything
// is a throwaway directory under the system temp dir, built by the self-test to
// prove the check can fail; the last test asserts that no graphic in this repo
// changed while the file ran.
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';

// ───────────────────────────── THE ONE LINE ─────────────────────────────
// How this app's bank is counted, for the count half of the check. Forms:
//   'none'                       this app's art states no number (every painted
//                                count in the manifest must then be 0)
//   'json:<dir>'                 sum of question entries in the JSON files under
//                                <dir> (a list, or a map with a 'questions' list)
//   'const:<file>#<name>'        a `const <name> = <int>;` in the Dart source
//   'count:<file>[+<file>]#<regex>'  regex matches across the named sources, with
//                                multiLine on; write it as a raw string, so a
//                                pattern keeps its backslashes
const String artBank = 'none';
// ────────────────────────────────────────────────────────────────────────

const String manifestPath = 'store/art_manifest.txt';

/// The roots the store uploads from, as .github/scripts/art_manifest.py states
/// them. One definition, written down twice, is the only way the writer and the
/// check cannot drift into disagreeing about what ships.
const List<String> shippingRoots = <String>[
  'store',
  'fastlane/screenshots',
  'fastlane/metadata',
  '.github/store-icons',
];

const List<String> notShipping = <String>[
  'assets/',
  'android/',
  'ios/',
  'test/',
  'integration_test/',
  // A capture is what a frame is composed from, not a graphic a store uploads,
  // and the manifest script has never listed one. Counting them here put them in
  // the stamp this file compares before and after its own tests, and the capture
  // harness rewrites every capture it takes on every run - so the test failed
  // whenever the shots harness wrote inside its window. That is a race between
  // two test files, not a stale capture: the diff is mtimes only, sizes equal.
  // Found in RoidNet-Ai/giftplanner on 2026-12-31; 25 of 26 repos that carry this
  // copy list 'store' in shippingRoots, so the race is latent in all of them and
  // fires the first time one grows a capture lane.
  'store/captures/',
  'store/captures_play/',
  'store/captures_tablet/',
];

/// Markers that mean a generator draws with fonts from the machine rather than
/// from the repo, mirroring frame_paths.SYSTEM_FONT_MARKERS.
const List<String> systemFontMarkers = <String>[
  '/usr/share/fonts',
  '/usr/local/share/fonts',
  'system font',
  'systemFont',
  'NotoSans-',
  'NotoSerif-',
];

final RegExp _image = RegExp(r'\.(png|jpg|jpeg|webp)$', caseSensitive: false);

/// SHA-256 over the bytes, in pure Dart so the check needs no new dependency.
String sha256Hex(List<int> data) {
  const k = <int>[
    0x428a2f98,
    0x71374491,
    0xb5c0fbcf,
    0xe9b5dba5,
    0x3956c25b,
    0x59f111f1,
    0x923f82a4,
    0xab1c5ed5,
    0xd807aa98,
    0x12835b01,
    0x243185be,
    0x550c7dc3,
    0x72be5d74,
    0x80deb1fe,
    0x9bdc06a7,
    0xc19bf174,
    0xe49b69c1,
    0xefbe4786,
    0x0fc19dc6,
    0x240ca1cc,
    0x2de92c6f,
    0x4a7484aa,
    0x5cb0a9dc,
    0x76f988da,
    0x983e5152,
    0xa831c66d,
    0xb00327c8,
    0xbf597fc7,
    0xc6e00bf3,
    0xd5a79147,
    0x06ca6351,
    0x14292967,
    0x27b70a85,
    0x2e1b2138,
    0x4d2c6dfc,
    0x53380d13,
    0x650a7354,
    0x766a0abb,
    0x81c2c92e,
    0x92722c85,
    0xa2bfe8a1,
    0xa81a664b,
    0xc24b8b70,
    0xc76c51a3,
    0xd192e819,
    0xd6990624,
    0xf40e3585,
    0x106aa070,
    0x19a4c116,
    0x1e376c08,
    0x2748774c,
    0x34b0bcb5,
    0x391c0cb3,
    0x4ed8aa4a,
    0x5b9cca4f,
    0x682e6ff3,
    0x748f82ee,
    0x78a5636f,
    0x84c87814,
    0x8cc70208,
    0x90befffa,
    0xa4506ceb,
    0xbef9a3f7,
    0xc67178f2,
  ];
  final h = <int>[
    0x6a09e667,
    0xbb67ae85,
    0x3c6ef372,
    0xa54ff53a,
    0x510e527f,
    0x9b05688c,
    0x1f83d9ab,
    0x5be0cd19,
  ];
  final msg = Uint8List.fromList(data);
  final bitLen = msg.length * 8;
  final withOne = msg.length + 1;
  final padded = withOne + ((56 - withOne % 64) % 64) + 8;
  final buf = Uint8List(padded)..setRange(0, msg.length, msg);
  buf[msg.length] = 0x80;
  for (var i = 0; i < 8; i++) {
    buf[padded - 1 - i] = (bitLen >> (8 * i)) & 0xff;
  }
  int rotr(int x, int n) => ((x >> n) | (x << (32 - n))) & 0xffffffff;
  for (var off = 0; off < padded; off += 64) {
    final w = List<int>.filled(64, 0);
    for (var i = 0; i < 16; i++) {
      w[i] =
          (buf[off + i * 4] << 24) |
          (buf[off + i * 4 + 1] << 16) |
          (buf[off + i * 4 + 2] << 8) |
          buf[off + i * 4 + 3];
    }
    for (var i = 16; i < 64; i++) {
      final s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >> 3);
      final s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >> 10);
      w[i] = (w[i - 16] + s0 + w[i - 7] + s1) & 0xffffffff;
    }
    var a = h[0], b = h[1], c = h[2], d = h[3];
    var e = h[4], f = h[5], g = h[6], hh = h[7];
    for (var i = 0; i < 64; i++) {
      final s1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
      final ch = (e & f) ^ ((~e & 0xffffffff) & g);
      final t1 = (hh + s1 + ch + k[i] + w[i]) & 0xffffffff;
      final s0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
      final maj = (a & b) ^ (a & c) ^ (b & c);
      final t2 = (s0 + maj) & 0xffffffff;
      hh = g;
      g = f;
      f = e;
      e = (d + t1) & 0xffffffff;
      d = c;
      c = b;
      b = a;
      a = (t1 + t2) & 0xffffffff;
    }
    h[0] = (h[0] + a) & 0xffffffff;
    h[1] = (h[1] + b) & 0xffffffff;
    h[2] = (h[2] + c) & 0xffffffff;
    h[3] = (h[3] + d) & 0xffffffff;
    h[4] = (h[4] + e) & 0xffffffff;
    h[5] = (h[5] + f) & 0xffffffff;
    h[6] = (h[6] + g) & 0xffffffff;
    h[7] = (h[7] + hh) & 0xffffffff;
  }
  final out = StringBuffer();
  for (final v in h) {
    out.write(v.toRadixString(16).padLeft(8, '0'));
  }
  return out.toString();
}

/// The number the art is allowed to state: the exact bank below a hundred, the
/// bank floored to a hundred at or above it.
int paintedFor(int bank) => bank < 100 ? bank : (bank ~/ 100) * 100;

String _rel(String root, String path) {
  final r = root.endsWith('/') ? root : '$root/';
  return path.startsWith(r) ? path.substring(r.length) : path;
}

/// The paths git tracks, or an empty set when this is not a git checkout.
///
/// The manifest is a committed file, so it can only describe what a fresh clone
/// has. Several repos generate their store art into a gitignored directory -
/// fastlane/screenshots/ is ignored in quitvaping.vapefree, whose 70 iOS frames
/// exist on disk after a build and nowhere in the repository - and demanding that
/// a committed manifest name them made this check permanently red there for a
/// reason that had nothing to do with the art. Read from git once per run.
Set<String> _trackedPaths(Directory root) {
  try {
    final r = Process.runSync('git', <String>[
      '-C',
      root.path,
      'ls-files',
      '-z',
    ]);
    if (r.exitCode != 0) return <String>{};
    final out = r.stdout as String;
    return out.split('\u0000').where((e) => e.isNotEmpty).toSet();
  } catch (_) {
    return <String>{};
  }
}

/// Every graphic a store uploads, by the writer's own definition.
///
/// A file the repository does not track is skipped when git can tell us what it
/// tracks, so this stays a check on committed art. When git cannot answer - the
/// self-tests below build plain temporary directories - every file on disk counts,
/// which is the older behaviour and the stricter one.
List<String> shippingFiles(Directory root) {
  final out = <String>[];
  final tracked = _trackedPaths(root);
  for (final shippingRoot in shippingRoots) {
    final dir = Directory('${root.path}/$shippingRoot');
    if (!dir.existsSync()) continue;
    for (final entity in dir.listSync(recursive: true, followLinks: false)) {
      if (entity is! File) continue;
      final rel = _rel(root.path, entity.path);
      if (!_image.hasMatch(rel)) continue;
      if (notShipping.any(rel.startsWith)) continue;
      if (tracked.isNotEmpty && !tracked.contains(rel)) continue;
      out.add(rel);
    }
  }
  out.sort();
  return out;
}

/// Whether fastlane itself uploads this path. supply reads the files directly
/// in each screenshot directory and the images/ tree; a screenshot's staging
/// subdirectory (designed/, ipad13/, raw/) is a source for the upload, not the
/// upload, and deliver reads the locale directory rather than its children.
const List<String> fastlaneScreenshotDirs = <String>[
  'phoneScreenshots',
  'sevenInchScreenshots',
  'tenInchScreenshots',
  'tvScreenshots',
  'wearScreenshots',
];

bool storeUploads(String path) {
  if (path.startsWith('.github/store-icons/')) return true;
  final images = path.indexOf('/images/');
  if (path.startsWith('fastlane/metadata/') && images > 0) {
    final rest = path.substring(images + '/images/'.length).split('/');
    if (rest.length == 1) return true;
    return rest.length == 2 && fastlaneScreenshotDirs.contains(rest.first);
  }
  final parts = path.split('/');
  return parts.length == 4 &&
      parts[0] == 'fastlane' &&
      parts[1] == 'screenshots';
}

/// The generator scripts in this repo that could draw with a system font.
String? systemFontsReason(Directory root) {
  for (final dirName in <String>['store', 'tools', 'tool', 'scripts']) {
    final dir = Directory('${root.path}/$dirName');
    if (!dir.existsSync()) continue;
    for (final entity in dir.listSync(recursive: true, followLinks: false)) {
      if (entity is! File) continue;
      if (!entity.path.endsWith('.py') && !entity.path.endsWith('.sh')) {
        continue;
      }
      final text = entity.readAsStringSync();
      for (final marker in systemFontMarkers) {
        if (text.contains(marker)) {
          return '${_rel(root.path, entity.path)} names $marker';
        }
      }
    }
  }
  return null;
}

/// What the one line says the bank is, or why it could not be read.
class Bank {
  const Bank(this.value, this.problem);
  final int value;
  final String? problem;
}

Bank readBank(String probe) {
  final p = probe.trim();
  if (p == 'none') return const Bank(0, null);
  final colon = p.indexOf(':');
  if (colon <= 0) {
    return Bank(
      -1,
      "artBank is '$probe', which is not one of the forms this file reads: "
      "none, json:<dir>, const:<file>#<name>, count:<file>+<file>#<pattern>",
    );
  }
  final kind = p.substring(0, colon);
  final arg = p.substring(colon + 1);
  if (kind == 'json') {
    final dir = Directory(arg);
    if (!dir.existsSync()) {
      return Bank(-1, 'artBank reads $arg, which is not in this repo');
    }
    var total = 0;
    var files = 0;
    for (final entity in dir.listSync(recursive: true, followLinks: false)) {
      if (entity is! File || !entity.path.endsWith('.json')) continue;
      if (entity.path.endsWith('manifest.json')) continue;
      final data = jsonDecode(entity.readAsStringSync());
      if (data is List) {
        total += data.length;
      } else if (data is Map && data['questions'] is List) {
        total += (data['questions'] as List<dynamic>).length;
      } else {
        return Bank(
          -1,
          '${entity.path} is neither a list of questions nor a map with a '
          "'questions' list, so artBank cannot count it",
        );
      }
      files++;
    }
    if (files == 0) {
      return Bank(
        -1,
        'artBank found no question files under $arg; the art would paint a '
        'number this repo cannot state',
      );
    }
    return Bank(total, null);
  }
  final hash = arg.lastIndexOf('#');
  if (hash <= 0) {
    return Bank(
      -1,
      "artBank is '$probe', which has no #<name> or #<pattern> part",
    );
  }
  final targets = arg.substring(0, hash);
  final what = arg.substring(hash + 1);
  if (kind == 'const') {
    final file = File(targets);
    if (!file.existsSync()) {
      return Bank(-1, 'artBank reads $what from $targets, which is not here');
    }
    final match = RegExp('const\\s+${RegExp.escape(what)}\\s*=\\s*(\\d+)\\s*;')
        .firstMatch(file.readAsStringSync());
    if (match == null) {
      return Bank(
        -1,
        'const $what is gone from $targets; the art would paint a number '
        'this repo cannot state',
      );
    }
    return Bank(int.parse(match.group(1)!), null);
  }
  if (kind == 'count') {
    var total = 0;
    for (final path in targets.split('+')) {
      final file = File(path.trim());
      if (!file.existsSync()) {
        return Bank(-1, 'artBank counts $path, which is not in this repo');
      }
      total += RegExp(
        what,
        multiLine: true,
      ).allMatches(file.readAsStringSync()).length;
    }
    if (total == 0) {
      return Bank(
        -1,
        "the pattern '$what' matched nothing in $targets; the art would "
        'paint a number this repo cannot state',
      );
    }
    return Bank(total, null);
  }
  return Bank(
    -1,
    "artBank is '$probe', and '$kind' is not a form this file reads",
  );
}

/// What one run measured, and everything it could not.
class ArtReport {
  ArtReport({
    required this.shipping,
    required this.rows,
    required this.claims,
    required this.bank,
    required this.failures,
    required this.notes,
  });

  final int shipping;
  final int rows;
  final int claims;
  final int bank;
  final List<String> failures;
  final List<String> notes;

  int get floor => paintedFor(bank);

  /// False only when there is nothing here to compare: no graphic a store
  /// uploads and no manifest naming one. The run says that by name rather than
  /// reporting clean, and does not invent a claim for a repo that has none.
  bool get measurable => shipping > 0 || rows > 0;

  String get summary =>
      'examined $rows of $shipping shipping graphics, '
      '$claims with a count claim, bank $bank, floor $floor';
}

ArtReport measure(Directory root, String probe) {
  final shipping = shippingFiles(root);
  final notes = <String>[];
  final failures = <String>[];
  final fontReason = systemFontsReason(root);
  final manifest = File('${root.path}/$manifestPath');

  if (!manifest.existsSync()) {
    if (shipping.isEmpty) {
      notes.add(
        'not measurable here: 0 graphics a store uploads under '
        '${shippingRoots.join(', ')}, and no $manifestPath',
      );
      return ArtReport(
        shipping: 0,
        rows: 0,
        claims: 0,
        bank: 0,
        failures: failures,
        notes: notes,
      );
    }
    failures.add(
      '${shipping.length} graphics a store uploads and no '
      '$manifestPath to compare them with, so every one of them can change '
      'with nothing going red. Run the writer that produces '
      '$manifestPath (${_writerFrom(const <String>[])}). First: '
      '${shipping.take(5).join(', ')}',
    );
    return ArtReport(
      shipping: shipping.length,
      rows: 0,
      claims: 0,
      bank: 0,
      failures: failures,
      notes: notes,
    );
  }

  final lines = manifest.readAsLinesSync();
  final writer = _writerFrom(lines);
  final listed = <String>{};
  var rows = 0;
  var claims = 0;
  var mismatches = 0;
  final bank = readBank(probe);
  if (bank.problem != null) failures.add(bank.problem!);

  for (final line in lines) {
    final trimmed = line.trim();
    if (trimmed.isEmpty || trimmed.startsWith('#')) continue;
    final parts = trimmed.split('\t');
    if (parts.length < 2 || parts.length > 3) {
      failures.add(
        '$manifestPath: malformed line (${parts.length} columns, '
        'expected path<TAB>sha256[<TAB>painted]): $trimmed',
      );
      continue;
    }
    final path = parts[0];
    final recorded = parts[1];
    // 0 means the art makes no count claim at all, which cannot drift.
    final painted = parts.length == 3 ? int.tryParse(parts[2]) : 0;
    listed.add(path);
    rows++;
    if (parts.length == 3) claims++;
    if (painted == null) {
      failures.add(
        '$manifestPath: $path has a painted count that is not a '
        'number: ${parts[2]}',
      );
      continue;
    }
    final file = File('${root.path}/$path');
    if (!file.existsSync()) {
      failures.add(
        '$path: named in $manifestPath and not on disk. Run $writer.',
      );
      continue;
    }
    final actual = sha256Hex(file.readAsBytesSync());
    if (actual != recorded) {
      mismatches++;
      failures.add(
        '$path: sha256 is $actual but the manifest records $recorded. '
        'The shipping image was changed without $writer, or a stale copy was '
        'left here.',
      );
    }
    if (bank.problem == null &&
        painted != 0 &&
        painted != paintedFor(bank.value)) {
      failures.add(
        '$path: the image paints $painted but the bank of '
        '${bank.value} states ${paintedFor(bank.value)}. Regenerate the art '
        'with $writer, or correct the line in $manifestPath.',
      );
    }
  }

  if (rows == 0) {
    failures.add(
      '$manifestPath has no rows: a manifest that names nothing '
      'checks nothing. Run $writer.',
    );
  }

  final unlisted = shipping.where((p) => !listed.contains(p)).toList();
  final uploaded = unlisted.where(storeUploads).toList();
  final staged = unlisted.where((p) => !storeUploads(p)).toList();
  for (final path in uploaded.take(8)) {
    failures.add(
      '$path: the store uploads this and $manifestPath does not name '
      'it, so it can change with nothing going red. Run $writer.',
    );
  }
  if (uploaded.length > 8) {
    failures.add(
      'and ${uploaded.length - 8} more uploaded graphics are not in '
      '$manifestPath (${uploaded.length} in total). Run $writer.',
    );
  }
  if (staged.isNotEmpty) {
    notes.add(
      '${staged.length} graphic(s) are staged and not uploaded '
      '(store/ and the screenshot subdirectories fastlane does not read), and '
      'are not in the manifest: ${staged.take(3).join(', ')}'
      '${staged.length > 3 ? ' and ${staged.length - 3} more' : ''}. '
      'Not measured, and not counted as a failure.',
    );
  }

  if (mismatches > 0 && fontReason != null) {
    failures.add(
      'cannot verify byte-identical output: the generator uses '
      'system fonts ($fontReason). A re-render on another machine can change '
      'these bytes without changing the picture; the comparison above is '
      'still against the committed bytes.',
    );
  }

  return ArtReport(
    shipping: shipping.length,
    rows: rows,
    claims: claims,
    bank: bank.value,
    failures: failures,
    notes: notes,
  );
}

/// The script that writes this repo's manifest, from the manifest's own header.
/// Falls back to a sentence rather than to a script name that may not exist: a
/// person told to run a script that is not in their repo learns to ignore the
/// check.
String _writerFrom(List<String> lines) {
  for (final line in lines) {
    final trimmed = line.trim();
    if (trimmed.startsWith('# writer:')) {
      return trimmed.substring('# writer:'.length).trim();
    }
  }
  return 'the script that writes $manifestPath in this repo';
}

/// size and mtime of every shipping graphic, to prove this file only reads.
Map<String, String> _stamp(Directory root) {
  final out = <String, String>{};
  for (final path in shippingFiles(root)) {
    final stat = File('${root.path}/$path').statSync();
    out[path] = '${stat.size}:${stat.modified.millisecondsSinceEpoch}';
  }
  return out;
}

/// A throwaway tree the self-test can break on purpose.
Directory _fixture(String manifestLine, {String graphic = 'png-bytes'}) {
  final dir = Directory.systemTemp.createTempSync('art_manifest_');
  Directory('${dir.path}/fastlane/metadata/android/en-US/images')
      .createSync(recursive: true);
  File('${dir.path}/fastlane/metadata/android/en-US/images/featureGraphic.png')
      .writeAsStringSync(graphic);
  final manifest = File('${dir.path}/$manifestPath');
  manifest.parent.createSync(recursive: true);
  manifest.writeAsStringSync(manifestLine);
  return dir;
}

void main() {
  late Map<String, String> before;

  setUpAll(() {
    before = _stamp(Directory.current);
  });

  test('the sha256 helper matches a known answer', () {
    expect(
      sha256Hex(utf8.encode('abc')),
      'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad',
      reason:
          'a hash function that is quietly wrong would pass every check '
          'below, so it is pinned to the published value for "abc"',
    );
    expect(
      sha256Hex(const <int>[]),
      'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    );
  });

  test('every shipping graphic matches the manifest and the bank', () {
    final report = measure(Directory.current, artBank);
    stdout.writeln('ART MANIFEST: ${report.summary}');
    for (final note in report.notes) {
      stdout.writeln('ART MANIFEST: $note');
    }
    if (!report.measurable) {
      stdout.writeln(
        'ART MANIFEST: nothing to compare in this repo - named, '
        'not passed silently',
      );
    }
    expect(report.failures, isEmpty, reason: report.failures.join('\n'));
  });

  test('the check fails when it should, and says why', () {
    final graphic = 'png-bytes';
    final good = sha256Hex(utf8.encode(graphic));

    final clean = _fixture(
      'fastlane/metadata/android/en-US/images/'
      'featureGraphic.png\t$good\n',
    );
    addTearDown(() => clean.deleteSync(recursive: true));
    final okReport = measure(clean, 'none');
    expect(okReport.measurable, isTrue);
    expect(
      okReport.failures,
      isEmpty,
      reason: 'a manifest that matches must pass, or the check is noise',
    );

    final stale = _fixture(
      'fastlane/metadata/android/en-US/images/'
      'featureGraphic.png\t${sha256Hex(utf8.encode('other'))}\n',
    );
    addTearDown(() => stale.deleteSync(recursive: true));
    final staleReport = measure(stale, 'none');
    expect(
      staleReport.failures,
      hasLength(1),
      reason: 'a changed byte must fail once, naming the path',
    );
    expect(
      staleReport.failures.single,
      startsWith(
        'fastlane/metadata/android/en-US/images/featureGraphic.png: sha256',
      ),
    );

    final gone = _fixture(
      'fastlane/metadata/android/en-US/images/'
      'featureGraphic.png\t$good\nfastlane/metadata/android/en-US/images/'
      'promoGraphic.png\t$good\n',
    );
    addTearDown(() => gone.deleteSync(recursive: true));
    expect(
      measure(gone, 'none').failures.single,
      startsWith(
        'fastlane/metadata/android/en-US/images/promoGraphic.png: '
        'named in store/art_manifest.txt and not on disk',
      ),
    );

    final unlisted = _fixture('# nothing named\n');
    File(
      '${unlisted.path}/fastlane/metadata/android/en-US/images/'
      'phoneScreenshots/01.png',
    ).createSync(recursive: true);
    File(
      '${unlisted.path}/fastlane/metadata/android/en-US/images/'
      'phoneScreenshots/01.png',
    ).writeAsStringSync('shot');
    addTearDown(() => unlisted.deleteSync(recursive: true));
    final unlistedReport = measure(unlisted, 'none');
    expect(
      unlistedReport.failures.any(
        (f) =>
            f.contains('phoneScreenshots/01.png') &&
            f.contains('does not name it'),
      ),
      isTrue,
      reason:
          'a graphic the store uploads and the manifest does not name is '
          'the defect this check exists for',
    );

    final claim = _fixture(
      'fastlane/metadata/android/en-US/images/'
      'featureGraphic.png\t$good\t1100\n',
    );
    addTearDown(() => claim.deleteSync(recursive: true));
    final claimReport = measure(claim, 'none');
    expect(
      claimReport.failures.any((f) => f.contains('paints 1100')),
      isTrue,
      reason: 'a count claim in a repo that declares no bank must fail',
    );

    final empty = Directory.systemTemp.createTempSync('art_manifest_empty_');
    addTearDown(() => empty.deleteSync(recursive: true));
    final emptyReport = measure(empty, 'none');
    expect(emptyReport.measurable, isFalse);
    expect(emptyReport.notes.single, contains('not measurable here'));
  });

  test('the one line reads the bank it names', () {
    final dir = Directory.systemTemp.createTempSync('art_manifest_bank_');
    addTearDown(() => dir.deleteSync(recursive: true));
    Directory('${dir.path}/assets/questions').createSync(recursive: true);
    File('${dir.path}/assets/questions/set1.json')
        .writeAsStringSync('[{"q":1},{"q":2},{"q":3}]');
    File('${dir.path}/assets/questions/set2.json')
        .writeAsStringSync('{"questions":[{"q":1},{"q":2}]}');
    expect(readBank('json:${dir.path}/assets/questions').value, 5);

    File('${dir.path}/lib/features/learn_tab.dart').createSync(recursive: true);
    File('${dir.path}/lib/features/learn_tab.dart')
        .writeAsStringSync('const lessonCount = 42;\n');
    expect(
      readBank('const:${dir.path}/lib/features/learn_tab.dart#lessonCount')
          .value,
      42,
    );

    File('${dir.path}/lib/core/questions.dart').createSync(recursive: true);
    File('${dir.path}/lib/core/questions.dart')
        .writeAsStringSync('const qs = [\n  Q(\n  Q(\n  Q(\n];\n');
    expect(
      readBank(
        'count:'
        '${dir.path}/lib/core/questions.dart#\\n  Q\\(',
      ).value,
      3,
    );

    expect(readBank('none').value, 0);
    expect(readBank('nonsense').problem, isNotNull);
    expect(
      readBank('const:${dir.path}/nope.dart#missing').problem,
      isNotNull,
      reason: 'a probe that reads nothing must say so, never return 0',
    );
  });

  test('this file does not write the art it reads', () {
    final after = _stamp(Directory.current);
    expect(
      after,
      equals(before),
      reason:
          'a test that rewrites shipped art turns a green run into a new '
          'committed set nobody chose; this one reads and compares',
    );
  });
}
