# Central Android verification

The entry point is .github/workflows/android-qa.yml in this public repository. After review and merge, manually select Android verification without release credentials on main. Confirm the full reviewed Islamic Quiz main SHA. Only the pinned revision is eligible. Each new revision requires updating the pin and reviewing its source. No push, PR, schedule or app job launches this workflow automatically.

- The runner fetches only the public app main branch by HTTPS without a credential. It rejects redirects and SHA drift. The repository and command list are fixed.
- The job uses a standard Linux runner with no repository permissions, no release environment, no secret expressions, no dependency cache and no published APK. The summary records the digest of the disposable x64 debug build. Logs are public. Do not pass credentials in inputs or source files.
- This is a QA signal only. A production build must use its own approved source and signing process. Do not upload the debug output to a store or download it into a privileged runner.
- A private repository stays private. Do not publish private code, copy it to this repository, or toggle visibility to save minutes. Use a separately authorized private runner for private sources. A public reusable workflow called from a private repository uses the caller's billing context.
- Check repository and inherited organization secret scopes separately before expanding. A workflow that requests no credentials does not prove the absence of credentials in other workflows.

The pilot trial uses an isolated branch with a one-time push condition. That condition is deliberately absent from the manual entry point.
