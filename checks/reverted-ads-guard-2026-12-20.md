# A commit that reverted the ad policy and deleted its own guard

Four app clones were found holding an unpushed commit on no branch, all with the
same subject: "Fail the release instead of shipping a paywall that cannot price".

| app | commit |
| --- | --- |
| zakatcalculator | 405705f |
| savingscircle.organizer | e6ceb01 |
| invoice | c9d9b3f |
| agecalculator.hijri | 916e1a0 |

Each one moves the 19 December ads and tracking campaign backwards:

- re-adds Google's public test ad units to the ad config;
- re-adds `NSUserTrackingUsageDescription` to Info.plist, and in zakatcalculator
  flips `NSPrivacyTracking` from false to true and adds a tracking domain;
- deletes `test/compliance_test.dart`, the scan that enforces no ATT, no
  tracking declaration and no test units;
- deletes `.github/workflows/check.yml`, the workflow that runs analyze and that
  scan on every push;
- and, per app, deletes more tests (`accent_migration_test` in
  savingscircle.organizer, `reports_narrow_test` in invoice, `share_card_test`
  and `urdu_glyphs_test` in agecalculator.hijri) and the `09_setup` /
  `09_reports` store frames in every fastlane locale it touches.

It removed the check that would have caught it. That is the reason this note
exists and the reason none of it was landed: a change that goes green by
deleting the test that fails is not a fix, and a change that restores tracking
after the owner removed it is not ours to make.

The four commits were dropped from the clones. This is a record of what was
found and why it was not carried forward, not a patch to apply.

Found on 20 December 2026 while cloning each repo's remote head fresh to apply a
build fix; the working clones were sitting on these commits instead of on
origin/main.
