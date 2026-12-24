# A widget test ships no fonts, so every glyph is an em box

A test that asserts on text metrics - does this line break, does this string
fit, how tall is that paragraph - measures a different app unless the faces are
registered first. `flutter_test` binds a fallback face in which every glyph is
roughly one em square: no kerning, no narrow `i`, no wide `m`. Inter's average
advance is about 0.5 em, so a fontless layout runs at close to twice the width
of the real thing.

## What it looked like

A mid-word-break gate reported two breaks in a German builder page and one in
the settings strip:

```
builder: PDF ex|p
home: Lokaler Gastmodu|s
```

Neither existed. "Gastmodus" is nine characters: 106.5pt wide in the em-box
face, about 58pt in Inter, and its box is 106.5pt. The word fitted twice over
in the app and not at all in the test, and the fix that followed - shortening
the German string - was a fix to a defect that was never there.

The same trap catches glyph-coverage and fit checks: a tofu check run without
the faces reports every character as missing, and a "does it fit" check reports
every string as too long.

## The fix

Register the families the theme names, before any tree exists:

```dart
setUpAll(() async {
  final inter = FontLoader('Inter')
    ..addFont(rootBundle.load('assets/fonts/resume/Inter-Regular.ttf'))
    ..addFont(rootBundle.load('assets/fonts/resume/Inter-Bold.ttf'));
  await inter.load();
  // Icons draw as empty boxes without this one.
  final icons = FontLoader('MaterialIcons')
    ..addFont(Future.value(ByteData.sublistView(
        File('$flutterRoot/bin/cache/artifacts/material_fonts/MaterialIcons-Regular.otf')
            .readAsBytesSync())));
  await icons.load();
});
```

`setUpAll`, not inside the test body: registering a face mid-test fires a
system-fonts-change relayout, and the callback it schedules outlives the tree
the test built. The framework then fails the test with "An animation is still
running even after the widget tree was disposed", which reads as an animation
bug and is not one.

## A detector needs a control

Once the real faces are in, a gate that finds nothing looks exactly like a gate
that measures nothing - the frame checker that let a cut word through had no
such line. Give the detector a case that must fail:

```dart
testWidgets('control: a word wider than its box is reported', (tester) async {
  await tester.pumpWidget(const MaterialApp(home: Scaffold(body: SizedBox(
      width: 60,
      child: Text('Bewerbermanagementsystemen',
          style: TextStyle(fontFamily: 'Inter', fontSize: 16))))));
  await tester.pump();
  final broken = [for (final p in tester.renderObjectList<RenderParagraph>(
      find.byType(RichText))) ...midWordBreaks(p)];
  expect(broken, isNotEmpty);
});
```

If the control passes, the clean results above it prove nothing.

## Where this was found

`RoidNet-Projects/airesumebuilder.atscv`, 24 December 2026: `test/text_wrap_gate_test.dart`.
Two earlier measurements of the same rule had already been withdrawn for
inventing breaks; this was the third fault in the same gate and the only one
that was in the harness rather than in the rule.
