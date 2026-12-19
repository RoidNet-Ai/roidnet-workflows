# Widget tests hang when an asset passes 50 KB

A widget test that loads an app asset over 50 KB never returns, and the harness
teardown that follows looks like a flaky runner. It is deterministic. This note
used to say the cause was a second `AppController.load()` in one isolate; that
was wrong, and the wrong version cost a night, so the correction is the whole
document now.

## What actually happens

`rootBundle.loadString` keeps the work in the current isolate for anything under
50 KB and hands anything larger to `compute`, which starts a new isolate. The
threshold is in the Flutter SDK, `services/asset_bundle.dart`, with the comment
"50 KB of data should take 2-3 ms to parse on a Moto G4".

An isolate started by `compute` never reports back under `flutter_test`. The
future never completes, the test dies with "did not complete" at the 10 or 60
second timeout, and the harness then tears down badly:

```
Bad state: Cannot close sink while adding stream.
package:flutter_tools/src/test/flutter_platform.dart
```

## How it was measured

In `citation`, `assets/content.json` at 49,250 bytes loaded in under a second.
The same file at 58,923 bytes - the library growing from 44 entries to 50 - hung
every time, three runs out of three, at the `loadString` await and nowhere else.
One `loadString` call on its own, in a widget test that does nothing else, hung
on the larger file. It is not the second load, not the number of tests, and not
the machine.

That is also why it hid: small files pass, single-file runs pass, and the app
that has just grown its content is the one that starts hanging.

## The fix

Read the bytes and decode them yourself, so asset size stops being a decision
about tests:

```dart
Future<Map<String, dynamic>> _readJson(String path) async {
  final data = await rootBundle.load(path);          // no compute(), any size
  final text = utf8.decode(
    data.buffer.asUint8List(data.offsetInBytes, data.lengthInBytes),
  );
  return (jsonDecode(text) as Map).cast<String, dynamic>();
}
```

`rootBundle.load` returns a ByteData in the current isolate whatever the size.
Decode it with `utf8.decode` and parse with `jsonDecode`.

This is fixed in the kit (`kit/lib/data/store.dart`, `_assetText`) and copied
into the apps that have taken the change. It is not a constraint on how large a
content pack may be - the pack can be any size.

## Do not

- Do not raise the test timeout. It only makes the hang slower to notice.
- Do not split tests to work around it. Splitting hides it until the asset grows
  again.
- Do not `--concurrency=1`. The hang is in one isolate, not across them.
