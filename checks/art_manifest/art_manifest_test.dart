// One file per repo, and the same file everywhere.
//
// The feature graphic a buyer sees is the copy under
// fastlane/metadata/android/<locale>/images/featureGraphic.png, which fastlane
// uploads. Nothing used to copy the generator's output there: on 2026-12-14
// awscloudpractitioner's shipping image still said 1,107 questions against a
// bank of 1,247, while the generator's own output in store/out was current. The
// count-claims gate reads text and cannot see paint, so this reads the bytes.
//
// store/art_manifest.txt is written by the repo's own art writer and carries
// path, sha256 and, where the art makes a count claim, the painted count. This test recomputes
// both. A stale copy, a skipped copy step and a bank move the art did not follow
// each fail here, and the failure names the path AND the writer that repo
// actually has, which is why the manifest carries a "# writer:" line: a person
// told to run a script that is not in their repo learns to ignore the check.
//
// Adoption, two files and one line:
//   1. copy this file to test/art_manifest_test.dart
//   2. copy art_bank.dart to test/art_bank.dart and write the one function that
//      answers "how many questions or lessons does this app ship" from the app's
//      own source or assets - not from the manifest, or the check would agree
//      with whatever the art says
//   3. have the art writer print a "# writer: <path>" line in the manifest
//
// Paths are never written into this file: the manifest names them, so a repo
// that ships three locales and a repo that ships one use the same test.
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';

import 'art_bank.dart';

import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';

/// SHA-256 over the bytes, in pure Dart so the check needs no new dependency.
/// A known answer is asserted below, because a hash function that is quietly
/// wrong would make every comparison in this file pass.
String sha256Hex(List<int> data) {
  const k = <int>[
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1,
    0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3,
    0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786,
    0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147,
    0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
    0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b,
    0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a,
    0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
    0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
  ];
  final h = <int>[
    0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
    0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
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
      w[i] = (buf[off + i * 4] << 24) |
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

/// The script that writes this repo's manifest, from the manifest's own header.
/// Falls back to a sentence rather than to a script name that may not exist.
String writerFrom(List<String> lines) {
  for (final line in lines) {
    final t = line.trim();
    if (t.startsWith('# writer:')) return t.substring('# writer:'.length).trim();
  }
  return 'the script that writes store/art_manifest.txt in this repo';
}

void main() {
  test('the sha256 helper matches a known answer', () {
    expect(sha256Hex(utf8.encode('abc')),
        'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad',
        reason: 'a hash function that is quietly wrong would pass every check '
            'below, so it is pinned to the published value for "abc"');
    expect(sha256Hex(const <int>[]),
        'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855');
  });

  test('every shipping graphic matches its hash and its painted count', () {
    final manifest = File('store/art_manifest.txt');
    expect(manifest.existsSync(), isTrue,
        reason: 'store/art_manifest.txt is what ties the shipping image to the '
            'bank; without it nothing checks the file the store uploads. It is '
            'written by this repo art writer - see docs/art-manifest.md');

    final lines = manifest.readAsLinesSync();
    final writer = writerFrom(lines);
    final bank = bankCount();
    final floor = paintedFor(bank);
    final bad = <String>[];
    var rows = 0;
    for (final line in lines) {
      final trimmed = line.trim();
      if (trimmed.isEmpty || trimmed.startsWith('#')) continue;
      final parts = trimmed.split('\t');
      // Two columns is the older manifest: path and sha256, no count claim. That
      // is 44 of the 48 repos that already write a manifest, so the test takes
      // both rather than asking 44 writers to change before the check can run.
      // A painted count of 0 means the same thing: this art makes no claim.
      expect(parts.length == 2 || parts.length == 3,
          isTrue, reason: 'malformed manifest line: $trimmed');
      final path = parts[0];
      final recorded = parts[1];
      final painted = parts.length == 3 ? int.parse(parts[2]) : 0;
      rows++;
      final f = File(path);
      if (!f.existsSync()) {
        bad.add('$path: missing. Run $writer.');
        continue;
      }
      final actual = sha256Hex(f.readAsBytesSync());
      if (actual != recorded) {
        bad.add('$path: sha256 is $actual but the manifest records $recorded. '
            'The shipping image was changed without $writer, or a stale copy was '
            'left here.');
      }
      // 0 means the art makes no count claim at all, which cannot drift.
      if (painted != 0 && painted != floor) {
        bad.add('$path: the image paints $painted but the bank of $bank states '
            '$floor. Regenerate the art with $writer.');
      }
    }
    expect(rows, greaterThanOrEqualTo(1),
        reason: 'the writer ships one graphic per shipping locale; finding '
            'fewer means the manifest stopped being written');
    expect(bad, isEmpty, reason: bad.join('\n'));
  });
}
