# One AppController.load() per test file

A test file that loads the app controller twice hangs on the second load, and
it hangs in a way that looks like a flaky runner. It is not. Read this before
adding a second widget test to a file, and before you attribute a suite timeout
to the machine.

## What happens

`AppController.load()` reads shared preferences and seeds the store. Call it
again in the same test isolate - a second `testWidgets` body, a second `test`
body, anything after the first has returned - and the second call does not come
back. The file stops, usually at the 10 or 60 second per-test timeout, and the
harness then tears down badly:

```
Bad state: Cannot close sink while adding stream.
package:flutter_tools/src/test/flutter_platform.dart
```

That teardown noise is the reason this was read as infrastructure for a night.

## Why it hid

Run the file alone and it passes: one load, one test, done. Run the whole
directory and it dies: several files' worth of loads land in one process, and
whichever file asks for the second one stops there. So the evidence pointed at
"the runner" and at "the second widget test in a file", and neither was the
cause. The cause is the second `load()`.

## The rule

One `AppController.load()` per test file. Every screen check in that file runs
off that one controller.

```dart
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  late AppController c;
  setUpAll(() async {
    SharedPreferences.setMockInitialValues({...});
    c = await AppController.load();   // once
  });

  testWidgets('the home screen draws', (tester) async { ... });
  testWidgets('the report screen draws', (tester) async { ... });
}
```

If a test needs a different stored state, change the state on the controller or
give that test its own file. Do not load a second controller to get a fresh one.

Not a retry, not a longer timeout, not `--concurrency=1`. A longer timeout only
makes the hang slower to notice.

## Where it was found

- `citation/test/app_test.dart` - two widget tests, each calling `load()`. Two
  consecutive runs hung at 60 seconds; merging them into one boot made three
  consecutive runs pass in about a second. The full directory then ran 54 tests
  in 23 seconds.
- The split `raw_key` files in the ten apps (`raw_key_test.dart`,
  `raw_key_ar_test.dart`, `raw_key_support.dart`) are a workaround with the same
  effect: one load per file, so the second one is never asked for.

## Before you write a second test that loads

Count the loads in the file you are about to edit. If there is already one, the
new test belongs in a new file.
