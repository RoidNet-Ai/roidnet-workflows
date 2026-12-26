// The one thing this repo has to say for itself: how many questions or lessons
// does the app actually ship?
//
// Read it from the app's own source or assets - a const the course tab draws, or
// a sum over the question files - never from store/art_manifest.txt. A bank read
// from the manifest agrees with whatever the art says, which is the defect the
// check exists to catch.
//
// Copy this file to test/art_bank.dart and fill in the body. If a repo ships art
// with no count claim at all, every painted count is 0 and this can return 0.
//
// Two real ones, as they were written in the repos that came first:
//
//   int bankCount([String file = 'lib/features/learn_tab.dart']) {
//     final source = File(file).readAsStringSync();
//     final match = RegExp(r'const lessonCount = (\d+);').firstMatch(source);
//     expect(match, isNotNull,
//         reason: 'lessonCount is gone from learn_tab.dart; the art would paint '
//             'nothing and this check would pass over an empty bank');
//     return int.parse(match!.group(1)!);
//   }
//
//   int bankCount([String dir = 'assets/questions']) {
//     var total = 0;
//     for (final file in Directory(dir).listSync()) {
//       if (file is! File || !file.path.endsWith('.json')) continue;
//       if (file.path.endsWith('manifest.json')) continue;
//       final data = jsonDecode(file.readAsStringSync());
//       final list = data is List ? data : (data as Map)['questions'] as List;
//       total += list.length;
//     }
//     return total;
//   }

int bankCount() => 0;
