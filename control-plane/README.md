# RoidNet Control Plane

The pilot treats the legacy app directory as a catalog. A single allowlisted Flutter application, Islamic Quiz, has execution support. Every other app is available for search and task planning only. The board preserves the legacy answer sheet layout and isolates it in a sandboxed frame. The public repository contains no downloaded sheets, account snapshots, user reviews, private instructions, credentials or financial data.

## Generate the dashboard

Run the **Control Plane checks** workflow manually after merge. Its downloadable artifact includes the offline Arabic board and an agent-facing JSON file. Pull requests run tests only and do not upload reports. To run from an authorized environment with Python 3.12:

~~~sh
cd control-plane
python -m pip install -r requirements.txt
python -m unittest discover -s tests
python sync.py
python tests/mcp_smoke.py
~~~

For the public repository reads use a GitHub read credential in the process environment as ROIDNET_GITHUB_READ_TOKEN. Without one, GitHub's anonymous request quota is usually insufficient. The report uses fixed repository paths and refuses a changed HTML answer template until reviewed. Regenerate on each work cycle. An HTML download is a dated snapshot, not a server. Browser tests also require Playwright and Chrome. For offline evidence, pipeline.py takes a prepared data directory. The optional observations.json and private financial data must never be committed or included in a public artifact.

## Execution

The app-side entry point runs in the application repository so existing organization secrets stay with their current consumers. The copy of runner.py in this folder is for preview and contract testing. Use the application workflow on main after reviewing its implementation. The controller only accepts literal workflow names. It monitors the child IDs returned by the GitHub REST API and stops on failure or identity drift.

~~~sh
python runner.py prepare --version 1.0.0+4
~~~

The preparation sequence covers Flutter analysis, tests, emulator and ad validation, metadata, Google Play, Apple, RevenueCat, AdMob, store art verification and signed builds. It may consume substantial Actions minutes. Preparation does not submit a version. Separate stages require a specific approval and a matching build for uploads. The confirmation text is a guard against mistakes, not an independent authorization boundary. Limit Actions write access to trusted operators and review the existing child workflow logs before use in a public repository. No automatic repeat of ambiguous writes. Manual recovery must start by inspecting the child workflow and store state. A successful run is not proof of store availability.

## Agents

Launch mcp_server.py over stdio with the same Python environment. The catalog, stage contracts and plan tools use the generated portfolio.json. Give agents access to your existing private skill source separately. No token belongs in the browser or a task. The optional dispatch_pilot_tests tool needs an authorized GitHub Actions write token via GH_TOKEN and ENABLE_PILOT_TESTS=1. It can only dispatch the pilot test stage once the app workflow is on main. Other actions stay in GitHub.

## Expansion

For each new app, validate package and bundle, approved locales, SDKs, product IDs, creative generation inputs and exact workflow contracts before enabling it. The shared store-sheet renderer is used only by projects with a compatible config, counts, captures and palette. The pilot checks the app's existing designed files and does not generate new artwork. Asset dimensions and unique bytes cannot decide artistic quality or guarantee competitive superiority. Manual review remains necessary for unverified declarations, signing, purchases, pricing and publishing.
