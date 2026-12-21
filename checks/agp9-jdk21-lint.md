# Release lint dies on JDK 17: AGP 9's lint needs Java 21

## The symptom

The release build gets through compiling everything and then fails inside a
dependency's lint task:

```
Execution failed for task ':webview_flutter_android:lintVitalAnalyzeRelease'.
> Unexpected failure during lint analysis (this is a bug in lint or one of the libraries it depends on)
  Message: 'java.lang.Object java.util.List.removeLast()'
  NoSuchMethodError: JavaDocParser.parseDataItem(JavaDocParser.kt:117)
```

The task belongs to the plugin, not the app, and nothing in the app's code
explains it. It looks like a lint bug and it is one, but the cause is the JVM.

## What is actually happening

`List.removeLast()` is a Java 21 method (`SequencedCollection`). AGP 9.3.1's
lint is compiled against Java 21 and calls it. If the build runs on JDK 17 the
method does not exist, so lint throws `NoSuchMethodError` inside its own doc
parser and the release fails.

## What to do

Run the release build on JDK 21. AGP 9 requires 17 at minimum and supports 21,
so 21 is the version the tooling was built for. In the shared release workflow:

```yaml
      - name: Set up Java 21
        uses: actions/setup-java@v4
        with:
          distribution: 'temurin'
          java-version: '21'
```

Do not turn off release lint (`checkReleaseBuilds = false`) to get past this.
That removes a real check from every release that app ever makes, to save an
evening.

## Where it was found

migrainediary, 21 December 2026. Six earlier failures had hidden it, because
the build never reached lint. Proved by changing only the JDK: run
`50805145807` on JDK 21 built the release APK that five runs on JDK 17 could
not.

## The general shape

AGP 9 moves faster than the plugins and the templates around it. Two of its
requirements have now each cost an evening on the same app: built-in Kotlin
disabled by the Flutter template while a plugin expects it (see
`agp9-built-in-kotlin.md`), and lint built against a JDK the workflow does not
install. When an AGP 9 build fails inside a dependency's tooling rather than in
the app's code, check the JDK and the Kotlin plugin before reading the app.

## What a never-completed build hides: seven causes, one commit

migrainediary had not completed a release build once since the commit that
added its ad formats. When it finally did, on 21 December, seven separate
defects had to be cleared in order, and each was invisible until the one in
front of it was fixed:

1. `java.util.Properties()` inside the `android {}` block of
   `build.gradle.kts` — `java` there is the Gradle extension, not the JDK
   package, so the script would not compile.
2. `GoogleMobileAdsPlugin.NativeAdFactory` — the type moved to the top level of
   the plugin's package in google_mobile_ads 9.
3. `nativeAd.context` — `NativeAd` has no context; the factory has to be given
   one.
4. file_picker's Kotlin never compiled: AGP 9 plus `builtInKotlin=false`
   (see `agp9-built-in-kotlin.md`).
5. `compileSdk` 36 against `flutter_local_notifications`, which needs 37.
6. Release lint on JDK 17 (this note).

The lesson is not the list, it is the shape: a build that has never once
finished can be hiding any number of independent faults, and the first error is
the only one anyone can see. When one fix unblocks a build, expect the next
defect immediately behind it, and do not read the second failure as the first
fix not working. Count the causes, not the attempts.
