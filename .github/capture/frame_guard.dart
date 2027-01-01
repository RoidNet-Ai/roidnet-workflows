// The per-frame guard for a store-capture harness.
//
// A capture pass is a list of frames, not one transaction. A harness that shoots
// sixty frames inside one test body loses all sixty when the first frame's
// preparation throws, and the run reports "failed" - which says nothing about
// any frame. This guard is the fix: each frame runs in its own guard, a failure
// is recorded with its reason, the app is recovered, and the pass carries on.
//
// Copy this file into the app's test support directory and use it as:
//
//   final guard = FrameGuard(tester, onRecover: () async {
//     await tester.pumpWidget(RepaintBoundary(key: key, child: RoidApp(controller: controller)));
//     await tester.pump(const Duration(milliseconds: 300));
//   });
//   await guard.frame('chapter', () async { ...prepare and shoot... });
//   guard.report();
//
// Rules this file exists to keep, each learned from a set that shipped without
// them:
//
//  * A frame that cannot be prepared costs its own frame. The run's result is a
//    list of frames with pass or fail and why, never one exit code that speaks
//    for sixty-two.
//  * A harness photographs a fixture; it must not change it. Copy the seeded
//    state at boot and compare it at the end of the pass: a tap that lands on a
//    checkbox instead of a header is a capture changing the data it photographs,
//    and nothing in the picture says so.
//  * A crop aligned at 0.0 clips Arabic and leaves English clean. Arabic's
//    ascenders and hamza rise above the text box that 0.0 puts on the viewport
//    edge; English's cap height does not. Align at 0.05.
//  * A caption's line count is measured, never estimated.
import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';

/// Runs each frame of a capture pass in its own guard and reports per frame.
class FrameGuard {
  FrameGuard(this.tester, {this.onRecover});

  final WidgetTester tester;

  /// Puts the app back into a shootable state after a frame fails. Without it,
  /// the frame after a failure inherits whatever the failed one left behind.
  final Future<void> Function()? onRecover;

  /// Frame name to the reason it could not be prepared, in the order it failed.
  final Map<String, String> failures = <String, String>{};

  /// Frames that were prepared and shot, in order.
  final List<String> shot = <String>[];

  /// Run one frame's preparation and shot. A throw is recorded, not rethrown.
  Future<void> frame(String name, Future<void> Function() body) async {
    try {
      await body();
      shot.add(name);
    } catch (e) {
      failures[name] = '$e';
      debugPrint('FRAME FAILED: $name: $e');
      if (onRecover != null) {
        try {
          await onRecover!();
        } catch (recoverError) {
          debugPrint('FRAME RECOVERY FAILED after $name: $recoverError');
        }
      }
    }
  }

  /// Print the pass result: one line naming every frame that failed and why.
  void report() {
    if (failures.isEmpty) {
      debugPrint('every frame in this pass was prepared and shot '
          '(${shot.length})');
      return;
    }
    debugPrint('FRAMES THAT COULD NOT BE PREPARED (${failures.length} of '
        '${shot.length + failures.length}): ${failures.keys.join(', ')}');
    failures.forEach((k, v) => debugPrint('  $k: $v'));
  }
}
