# AGP 9 plus the template's `builtInKotlin=false` hides a plugin's Kotlin

Read this before you debug "cannot find symbol" for a plugin class on Android.

## The symptom

The release build compiles Dart and the app's own Kotlin, then dies compiling
the generated registrant:

```
GeneratedPluginRegistrant.java:29: error: cannot find symbol
      flutterEngine.getPlugins().add(new com.mr.flutter.plugin.filepicker.FilePickerPlugin());
  symbol:   class FilePickerPlugin
  location: package com.mr.flutter.plugin.filepicker
```

The plugin is in `pubspec.yaml`, `flutter pub get` resolved it, and the class
looks present in the pub cache. `flutter analyze` and `flutter test` are green,
because neither of them builds Android.

## What is actually happening

Flutter's Android template writes two settings into `android/gradle.properties`:

```
android.newDsl=false
android.builtInKotlin=false
```

With AGP 9, a plugin can take one of two paths in its own `android/build.gradle`:

- apply the Kotlin Gradle Plugin itself, or
- skip it and rely on AGP 9's built-in Kotlin support.

file_picker 11.0.3 takes the second path:

```groovy
def isAgp9OrAbove = com.android.Version.ANDROID_GRADLE_PLUGIN_VERSION.tokenize('.')[0].toInteger() >= 9
apply plugin: 'com.android.library'
if (!isAgp9OrAbove) {
    apply plugin: 'org.jetbrains.kotlin.android'
}
```

Under AGP 9 it applies no Kotlin plugin, because it expects AGP to compile its
Kotlin. This app disables that with `android.builtInKotlin=false`, so the
plugin's Kotlin is never compiled at all. The AAR builds with no classes in it,
and the registrant that references the plugin class fails to compile.

file_picker 10.3.10 applies the Kotlin plugin unconditionally, which is why
pinning back to `^10.3.3` makes the error go away.

## Versions this was seen on

- Flutter 3.50.3, AGP 9.3.1, Gradle 9.5.0, JDK 17
- file_picker 11.0.3 broken, 10.3.10 fine
- migrainediary, 21 December 2026

## What to do

In order of preference:

1. Move the plugin to a version that applies the Kotlin plugin itself, or that
   ships its Android code as Java. Check its `android/build.gradle` for the
   `isAgp9OrAbove` pattern above.
2. Wait for the plugin to support AGP's built-in Kotlin, and for Flutter to stop
   disabling it.
3. Do not flip `android.builtInKotlin` in the app to make one plugin compile.
   That flag is Flutter's, it is there because the Flutter Gradle plugin is not
   ready for built-in Kotlin, and turning it on trades one broken plugin for a
   broken build.

## The general shape

This breaks one plugin at a time, as plugins adopt the AGP 9 path. It will look
different every time: a missing class, a missing method, an empty AAR. The tell
is always the same, so check two things before anything else:

- `android/gradle.properties` carries `android.builtInKotlin=false`
- the failing plugin's `android/build.gradle` skips `org.jetbrains.kotlin.android`
  when AGP is 9 or above

## Related, and next door

`flutter_local_notifications` needs `compileSdk = 37`. With the Flutter default
(36) it is a warning until the build reaches `:app:checkReleaseAarMetadata`,
where it becomes a hard error. That one is fixed in the app:

```kotlin
compileSdk = 37
```
