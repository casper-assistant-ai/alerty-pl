# Changelog

Built by `scripts/changelog.py` from [Conventional Commits](https://www.conventionalcommits.org) and the version tags; versions follow [semver](https://semver.org). Do not edit by hand.

## Unreleased

### ci

- **site:** rerun Worker preflight after the sent seed (#1014) ([f08ebd4](https://github.com/casper-assistant-ai/alerty-pl/commit/f08ebd4))

### chore

- **site:** regenerate blog pages and sitemap ([2e8b947](https://github.com/casper-assistant-ai/alerty-pl/commit/2e8b947))
- **site:** regenerate blog pages and sitemap ([bad5e2c](https://github.com/casper-assistant-ai/alerty-pl/commit/bad5e2c))

## 1.43.0 (2027-01-02)

### feat

- **site:** serve shelter pages from shard files ([c3d78a6](https://github.com/casper-assistant-ai/alerty-pl/commit/c3d78a6))
- **site:** read live alerts from the Worker API on the public host ([48424f6](https://github.com/casper-assistant-ai/alerty-pl/commit/48424f6))
- **site:** serve alerty.klioba.com from a Cloudflare Worker ([bf1361b](https://github.com/casper-assistant-ai/alerty-pl/commit/bf1361b))
- **site:** add shelter page scope flags ([2a38143](https://github.com/casper-assistant-ai/alerty-pl/commit/2a38143))
- **site:** add shelter and alert-history programmatic pages ([abca362](https://github.com/casper-assistant-ai/alerty-pl/commit/abca362))

### fix

- **update:** retry data pushes when main moved ([8cd3857](https://github.com/casper-assistant-ai/alerty-pl/commit/8cd3857))
- **site:** seed sent alerts before deploy and keep the VM off (#1012) ([102c5ba](https://github.com/casper-assistant-ai/alerty-pl/commit/102c5ba))
- **site:** stop backlog notifications and seed already-sent alerts (#1008) ([8285542](https://github.com/casper-assistant-ai/alerty-pl/commit/8285542))
- **site:** drop stale-data warning, refresh every 5 minutes, rewrite footer (#988) ([7ccfbdf](https://github.com/casper-assistant-ai/alerty-pl/commit/7ccfbdf))
- **site:** align blog articles in one readable column ([e48afae](https://github.com/casper-assistant-ai/alerty-pl/commit/e48afae))
- **site:** keep the ESLint ignore list unchanged ([bab0ed3](https://github.com/casper-assistant-ai/alerty-pl/commit/bab0ed3))
- **site:** restore shelter map and blog article width (#980) ([783a102](https://github.com/casper-assistant-ai/alerty-pl/commit/783a102))
- **site:** show shelter markers on the lazy maps ([82c2f1c](https://github.com/casper-assistant-ai/alerty-pl/commit/82c2f1c))
- **site:** correct Polish counts and generated page titles ([d5b7d4d](https://github.com/casper-assistant-ai/alerty-pl/commit/d5b7d4d))
- **site:** load Leaflet from a fixed vendor path ([730cac3](https://github.com/casper-assistant-ai/alerty-pl/commit/730cac3))

### test

- **site:** match notification mock hosts by URL hostname ([e471fc4](https://github.com/casper-assistant-ai/alerty-pl/commit/e471fc4))

### ci

- **site:** deploy the preflight Worker from a repository config (#1005) ([d214d13](https://github.com/casper-assistant-ai/alerty-pl/commit/d214d13))
- **site:** start Worker preflight from a merged stage file (#1004) ([19316c2](https://github.com/casper-assistant-ai/alerty-pl/commit/19316c2))
- **site:** point Wrangler at D1 and run cutover only on dispatch (#1001) ([b4fdea5](https://github.com/casper-assistant-ai/alerty-pl/commit/b4fdea5))
- **site:** create the D1 database through the Cloudflare API (#998) ([cb3c045](https://github.com/casper-assistant-ai/alerty-pl/commit/cb3c045))
- **site:** fix the cutover workflow YAML so the run can start (#997) ([2d3a259](https://github.com/casper-assistant-ai/alerty-pl/commit/2d3a259))
- **site:** start the Worker cutover when its workflow lands on main (#994) ([8563c9a](https://github.com/casper-assistant-ai/alerty-pl/commit/8563c9a))
- **site:** add the owner-approved Worker cutover workflow (#991) ([35ec70e](https://github.com/casper-assistant-ai/alerty-pl/commit/35ec70e))
- **update:** scrape RCB on the pl-home runner (#984) ([5316030](https://github.com/casper-assistant-ai/alerty-pl/commit/5316030))
- **workflows:** site-fixer: add docs/en/** and docs/uk/** to allowed-files (#976) ([c04bea9](https://github.com/casper-assistant-ai/alerty-pl/commit/c04bea9))
- **codeql:** ignore generated shelter and history pages ([8bd2a4d](https://github.com/casper-assistant-ai/alerty-pl/commit/8bd2a4d))
- **workflows:** site-fixer: timeout-minutes 30 → 40 (#967) ([d40cfe8](https://github.com/casper-assistant-ai/alerty-pl/commit/d40cfe8))
- **workflows:** raise Update data timeout to 25 minutes ([0168455](https://github.com/casper-assistant-ai/alerty-pl/commit/0168455))

### chore

- **process:** update reliability rules and failure ledger for 2027-01-02 (#1011) ([a2a90c5](https://github.com/casper-assistant-ai/alerty-pl/commit/a2a90c5))
- **site:** regenerate blog pages and sitemap ([b39f61f](https://github.com/casper-assistant-ai/alerty-pl/commit/b39f61f))
- **site:** regenerate blog pages and sitemap ([cd62b7b](https://github.com/casper-assistant-ai/alerty-pl/commit/cd62b7b))
- **site:** regenerate blog pages and sitemap ([43403c8](https://github.com/casper-assistant-ai/alerty-pl/commit/43403c8))
- **site:** regenerate blog pages and sitemap ([e458db7](https://github.com/casper-assistant-ai/alerty-pl/commit/e458db7))
- **process:** retro 2027-01-02, dev share 9% (#1002) ([0cf2db8](https://github.com/casper-assistant-ai/alerty-pl/commit/0cf2db8))
- **site:** regenerate blog pages and sitemap ([b9ef370](https://github.com/casper-assistant-ai/alerty-pl/commit/b9ef370))
- **site:** regenerate blog pages and sitemap ([c49d5c8](https://github.com/casper-assistant-ai/alerty-pl/commit/c49d5c8))
- **site:** regenerate blog pages and sitemap ([a364e34](https://github.com/casper-assistant-ai/alerty-pl/commit/a364e34))
- **site:** regenerate blog pages and sitemap ([f0363ae](https://github.com/casper-assistant-ai/alerty-pl/commit/f0363ae))
- **site:** regenerate blog pages and sitemap ([b98fa89](https://github.com/casper-assistant-ai/alerty-pl/commit/b98fa89))
- **site:** regenerate blog pages and sitemap ([5e76d41](https://github.com/casper-assistant-ai/alerty-pl/commit/5e76d41))
- **site:** regenerate blog pages and sitemap ([ffd3a6c](https://github.com/casper-assistant-ai/alerty-pl/commit/ffd3a6c))
- **site:** regenerate blog pages and sitemap ([f573817](https://github.com/casper-assistant-ai/alerty-pl/commit/f573817))
- **site:** regenerate blog pages and sitemap ([88fe7b0](https://github.com/casper-assistant-ai/alerty-pl/commit/88fe7b0))
- **site:** regenerate blog pages and sitemap ([3c51c20](https://github.com/casper-assistant-ai/alerty-pl/commit/3c51c20))
- **site:** regenerate blog pages and sitemap ([120bb5b](https://github.com/casper-assistant-ai/alerty-pl/commit/120bb5b))
- **site:** regenerate blog pages and sitemap ([de99eed](https://github.com/casper-assistant-ai/alerty-pl/commit/de99eed))
- **site:** regenerate blog pages and sitemap ([bad42e8](https://github.com/casper-assistant-ai/alerty-pl/commit/bad42e8))
- **site:** regenerate blog pages and sitemap ([b6191bd](https://github.com/casper-assistant-ai/alerty-pl/commit/b6191bd))
- **site:** regenerate blog pages and sitemap ([262f531](https://github.com/casper-assistant-ai/alerty-pl/commit/262f531))
- **site:** regenerate blog pages and sitemap ([ce4b0f1](https://github.com/casper-assistant-ai/alerty-pl/commit/ce4b0f1))
- **site:** regenerate blog pages and sitemap ([c55a182](https://github.com/casper-assistant-ai/alerty-pl/commit/c55a182))
- **site:** regenerate blog pages and sitemap ([c977833](https://github.com/casper-assistant-ai/alerty-pl/commit/c977833))
- **site:** regenerate blog pages and sitemap ([478b0b7](https://github.com/casper-assistant-ai/alerty-pl/commit/478b0b7))
- **site:** regenerate blog pages and sitemap ([4e6fcfd](https://github.com/casper-assistant-ai/alerty-pl/commit/4e6fcfd))
- **site:** retrigger checks after the security diff timeout ([20113e6](https://github.com/casper-assistant-ai/alerty-pl/commit/20113e6))

## 1.42.0 (2027-01-02)

### feat

- **site:** add AI-readiness metadata, llms.txt and homepage copy ([400575c](https://github.com/casper-assistant-ai/alerty-pl/commit/400575c))

### fix

- **site:** parse homepage HTML without a case-sensitive script regex ([dd8840b](https://github.com/casper-assistant-ai/alerty-pl/commit/dd8840b))

## 1.41.1 (2027-01-02)

### fix

- **map:** record the third Kh-101 of 20 Nov 2026 and later incursions ([bbab2e5](https://github.com/casper-assistant-ai/alerty-pl/commit/bbab2e5))

## 1.41.0 (2027-01-02)

### feat

- **blog:** publish Alert RCB smog article (#913) ([ed54ce6](https://github.com/casper-assistant-ai/alerty-pl/commit/ed54ce6))

### fix

- **site:** publish saved data when the RCB scrape fails (#958) ([e5b61b0](https://github.com/casper-assistant-ai/alerty-pl/commit/e5b61b0))

### ci

- **workflows:** pr-fixer: timeout-minutes 30 → 40 (corrected) (#927) ([60fde1c](https://github.com/casper-assistant-ai/alerty-pl/commit/60fde1c))
- **workflows:** models: nemotron-3-ultra-550b-a55b, nemotron-3.5-super-vl-120b-a12b, glm-5.3-flash, step-5 (#908) ([06cc468](https://github.com/casper-assistant-ai/alerty-pl/commit/06cc468))
- **workflows:** models: nemotron-3-ultra-550b-a55b, nemotron-3.5-super-vl-120b-a12b, step-5-preview, kimi- (#859) ([0cab179](https://github.com/casper-assistant-ai/alerty-pl/commit/0cab179))

## 1.40.4 (2026-12-31)

### fix

- fix(map, site): ensure mobile tap targets on zoom controls and comparison page (#856) ([c046eed](https://github.com/casper-assistant-ai/alerty-pl/commit/c046eed))

## 1.40.3 (2026-12-31)

### fix

- **site:** send ?lang= to language paths and inline JSON-LD (#854) ([808c56b](https://github.com/casper-assistant-ai/alerty-pl/commit/808c56b))

## 1.40.2 (2026-12-31)

### fix

- **parser:** add retry logic for GET requests in security_alerts.py (#853) ([99e3352](https://github.com/casper-assistant-ai/alerty-pl/commit/99e3352))

### ci

- **workflows:** models: nemotron-3-ultra-550b-a55b, nemotron-3.5-super-vl-120b-a12b, glm-5.3-flash, step-5 (#851) ([7b86466](https://github.com/casper-assistant-ai/alerty-pl/commit/7b86466))

### chore

- **process:** failure ledger — CI on main failed 6 times in the week to 12-30 (#847) ([d274448](https://github.com/casper-assistant-ai/alerty-pl/commit/d274448))

## 1.40.1 (2026-12-30)

### fix

- **site:** larger axis text and visible keyboard focus in analytics (#845) ([f2df1df](https://github.com/casper-assistant-ai/alerty-pl/commit/f2df1df))

### chore

- **process:** retro 2026-12-30, dev share 6% (#846) ([ab5def5](https://github.com/casper-assistant-ai/alerty-pl/commit/ab5def5))

## 1.40.0 (2026-12-30)

### feat

- **blog:** publish Co to jest Alert RCB and shorten UK/EN descriptions (#842) ([d6623b5](https://github.com/casper-assistant-ai/alerty-pl/commit/d6623b5))

## 1.39.2 (2026-12-30)

### fix

- **map:** draw histogram days only inside the chosen period (#841) ([60dd4cb](https://github.com/casper-assistant-ai/alerty-pl/commit/60dd4cb))

## 1.39.1 (2026-12-30)

### fix

- **site:** make logo tap target at least 24 px tall on phones (#840) ([eebac86](https://github.com/casper-assistant-ai/alerty-pl/commit/eebac86))

### chore

- **process:** failure ledger for the week to 2026-12-29 (#838) ([53bdbf4](https://github.com/casper-assistant-ai/alerty-pl/commit/53bdbf4))
- **process:** retro 2026-12-29, dev share 5% (#837) ([d54bea8](https://github.com/casper-assistant-ai/alerty-pl/commit/d54bea8))

## 1.39.0 (2026-12-29)

### feat

- **site:** add crawlable Ukrainian and English URLs (#835) ([08ef845](https://github.com/casper-assistant-ai/alerty-pl/commit/08ef845))

## 1.38.2 (2026-12-29)

### fix

- **site:** make the blog back link and the 404 page links 24 px tap targets (#834) ([39da652](https://github.com/casper-assistant-ai/alerty-pl/commit/39da652))

## 1.38.1 (2026-12-29)

### fix

- **ci:** restore Pages OIDC permission in Update data (#818) ([c7af22e](https://github.com/casper-assistant-ai/alerty-pl/commit/c7af22e))

### test

- **parser:** lock the parser-doctor's clean bill on every saved gov.pl page (#828) ([82ee4d9](https://github.com/casper-assistant-ai/alerty-pl/commit/82ee4d9))

### ci

- **workflows:** update.yml: run build_blog.py and commit regenerated docs (#821) ([466fcbc](https://github.com/casper-assistant-ai/alerty-pl/commit/466fcbc))

### chore

- **process:** failure ledger for the last 7 days; issue-worker rule for generated docs (#822) ([66e5a5c](https://github.com/casper-assistant-ai/alerty-pl/commit/66e5a5c))

## 1.38.0 (2026-12-29)

### feat

- **site:** add a Markdown blog with generated pages and sitemap (#813) ([cb95169](https://github.com/casper-assistant-ai/alerty-pl/commit/cb95169))

### test

- **shelters:** add node tests for docs/shelters.js (#564) ([6891db0](https://github.com/casper-assistant-ai/alerty-pl/commit/6891db0))

### ci

- **smoke:** warn and pass when gov.pl is unreachable (#814) ([709d978](https://github.com/casper-assistant-ai/alerty-pl/commit/709d978))
- **workflows:** models: nemotron-3.5-super-vl-120b-a12b, nemotron-3-nano-omni-30b-a3b-reasoning, qwen4-35b (#749) ([65782d1](https://github.com/casper-assistant-ai/alerty-pl/commit/65782d1))
- **workflows:** models: nemotron-3.5-super-vl-120b-a12b, nemotron-3-nano-omni-30b-a3b-reasoning, qwen4-35b (#708) ([11cd232](https://github.com/casper-assistant-ai/alerty-pl/commit/11cd232))
- **workflows:** models: nemotron-3.5-super-vl-120b-a12b, glm-5.3-flash, nemotron-3-nano-omni-30b-a3b-reaso (#618) ([26565af](https://github.com/casper-assistant-ai/alerty-pl/commit/26565af))
- **workflows:** models: nemotron-3.5-super-vl-120b-a12b, glm-5.3-flash, nemotron-3-ultra-550b-a55b, nemotr (#591) ([856a0dd](https://github.com/casper-assistant-ai/alerty-pl/commit/856a0dd))
- **workflows:** workflow-change: remove unused id-token: write from .github/workflows/update.yml (#578 fin (#581) ([d304c47](https://github.com/casper-assistant-ai/alerty-pl/commit/d304c47))

### chore

- **process:** retro 2026-12-28, dev share 3% (#811) ([9b9b49b](https://github.com/casper-assistant-ai/alerty-pl/commit/9b9b49b))
- **process:** failure ledger after the 12-28 failures (#809) ([9f16f6b](https://github.com/casper-assistant-ai/alerty-pl/commit/9f16f6b))
- **process:** update failure ledger counts for the last 7 days (#563) ([deccd57](https://github.com/casper-assistant-ai/alerty-pl/commit/deccd57))
- **process:** retro 2026-12-22, dev share 32% (#562) ([4c52559](https://github.com/casper-assistant-ai/alerty-pl/commit/4c52559))

## 1.37.13 (2026-12-22)

### fix

- **agent-tooling:** list workflow-change issues in the failure report (#561) ([1fcb143](https://github.com/casper-assistant-ai/alerty-pl/commit/1fcb143))

### chore

- **process:** update failure ledger counts (unread 12 -> 11) (#559) ([101cab6](https://github.com/casper-assistant-ai/alerty-pl/commit/101cab6))
- **process:** retro 2026-12-21, dev share 29% (#558) ([ae32d44](https://github.com/casper-assistant-ai/alerty-pl/commit/ae32d44))
- **improvements:** drop the done shelters nearest-search test item (#554) ([1b32389](https://github.com/casper-assistant-ai/alerty-pl/commit/1b32389))

## 1.37.12 (2026-12-20)

### fix

- **site:** stop fetching the retired service\u0027s icon.svg on the notifications page (#550) ([e02fee0](https://github.com/casper-assistant-ai/alerty-pl/commit/e02fee0))

### docs

- drop done improvement: hourBins Warsaw-hour test on main (#543) ([d9f7725](https://github.com/casper-assistant-ai/alerty-pl/commit/d9f7725))
- **process:** document WORKFLOW_DEPLOY_KEY rotation policy (#538) ([ab45c8d](https://github.com/casper-assistant-ai/alerty-pl/commit/ab45c8d))

### test

- **parser:** cover two-night weather, zgorzelecki water and Gliwice drill alerts (#546) ([9281b35](https://github.com/casper-assistant-ai/alerty-pl/commit/9281b35))

### ci

- **workflows:** models: nemotron-3.5-super-vl-120b-a12b, glm-5.3-flash, nemotron-3-ultra-550b-a55b, step-5 (#542) ([dc63c11](https://github.com/casper-assistant-ai/alerty-pl/commit/dc63c11))
- **workflows:** models: nemotron-3.5-super-vl-120b-a12b, nemotron-3-ultra-550b-a55b, glm-5.3-flash, step-5 (#540) ([d4dda87](https://github.com/casper-assistant-ai/alerty-pl/commit/d4dda87))
- **workflows:** models: nemotron-3.5-super-vl-120b-a12b, nemotron-3-ultra-550b-a55b, step-5-preview, minim (#530) ([8b15a8c](https://github.com/casper-assistant-ai/alerty-pl/commit/8b15a8c))

### chore

- **process:** failure patterns of 12-14 to 12-20 (#551) ([49b45b4](https://github.com/casper-assistant-ai/alerty-pl/commit/49b45b4))
- **process:** retro 2026-12-20, dev share 22% (#547) ([b1dd2e7](https://github.com/casper-assistant-ai/alerty-pl/commit/b1dd2e7))
- **process:** retro 2026-12-19, dev share 31% (#541) ([9550e4e](https://github.com/casper-assistant-ai/alerty-pl/commit/9550e4e))
- **process:** failure ledger week to 2026-12-18: model signatures and one-offs only (#536) ([073b02d](https://github.com/casper-assistant-ai/alerty-pl/commit/073b02d))
- **process:** retro 2026-12-18, dev share 33% (#535) ([f2abead](https://github.com/casper-assistant-ai/alerty-pl/commit/f2abead))
- **process:** remove done Web Push service worker item from improvements backlog (#534) ([2cffe32](https://github.com/casper-assistant-ai/alerty-pl/commit/2cffe32))
- **process:** failure ledger updates and two reliability rules (#533) ([7594a89](https://github.com/casper-assistant-ai/alerty-pl/commit/7594a89))

## 1.37.11 (2026-12-17)

### fix

- **changelog:** map workflow self-update commit 57f31ae to ci(workflow) (#524) ([56bb020](https://github.com/casper-assistant-ai/alerty-pl/commit/56bb020))

### docs

- **process:** add WORKFLOW_DEPLOY_KEY rotation policy to improvements backlog (#519) ([de3e7be](https://github.com/casper-assistant-ai/alerty-pl/commit/de3e7be))

### style

- **site:** remove blink animation, improve skip link & raid-tick focus (#508) ([f11f501](https://github.com/casper-assistant-ai/alerty-pl/commit/f11f501))

### test

- **sw:** add node test for service worker and guard unsafe URLs (#520) ([6fb8335](https://github.com/casper-assistant-ai/alerty-pl/commit/6fb8335))
- **agents:** add prompt injection test cases for agent workflows (#518) ([b054141](https://github.com/casper-assistant-ai/alerty-pl/commit/b054141))
- **parser:** add tests for three uncovered alert kinds (#507) ([304e6ff](https://github.com/casper-assistant-ai/alerty-pl/commit/304e6ff))

### build

- **deps:** vite 8.3.7 and cross-spawn 7.1.2 in the vendored dashboard, and Dependabot may do it next time ([ac3c4cf](https://github.com/casper-assistant-ai/alerty-pl/commit/ac3c4cf))

### ci

- **workflow:** timeout-minutes 25 -> 45 ([57f31ae](https://github.com/casper-assistant-ai/alerty-pl/commit/57f31ae))

### chore

- **process:** ledger of 2026-12-16: slow-model 24, provider-overload 12, cut-answer 4, CAO engine-crash 4 (#502) ([64ccb2f](https://github.com/casper-assistant-ai/alerty-pl/commit/64ccb2f))
- **process:** retro 2026-12-16, dev share 45% (#505) ([57dee4a](https://github.com/casper-assistant-ai/alerty-pl/commit/57dee4a))

## 1.37.10 (2026-12-16)

### fix

- **agent-pr-gate:** an agent's pull request is merged by the first gate run, not the third ([9f5bbc2](https://github.com/casper-assistant-ai/alerty-pl/commit/9f5bbc2))

## 1.37.9 (2026-12-16)

### fix

- **process-doctor:** the report says which workflow runs well again ([0656df6](https://github.com/casper-assistant-ai/alerty-pl/commit/0656df6))

## 1.37.8 (2026-12-16)

### fix

- **agent-retry:** the workflow file itself says whether a run is out of date ([722efbb](https://github.com/casper-assistant-ai/alerty-pl/commit/722efbb))

### test

- **toolchain:** no argument named after secrets, which CodeQL took for a stored one ([f192114](https://github.com/casper-assistant-ai/alerty-pl/commit/f192114))
- **shelters:** the geocode query and label come from common.js, with node tests (#486) ([dd82970](https://github.com/casper-assistant-ai/alerty-pl/commit/dd82970))

### ci

- **ci-doctor:** it starts after a failed run only ([a2e9262](https://github.com/casper-assistant-ai/alerty-pl/commit/a2e9262))
- **clock:** the repository keeps its own time, since GitHub drops most scheduled runs ([b523f66](https://github.com/casper-assistant-ai/alerty-pl/commit/b523f66))
- **agents:** the models, the retries and the compiler look after themselves ([e522ecf](https://github.com/casper-assistant-ai/alerty-pl/commit/e522ecf))
- **workflows:** ci-doctor, issue-triage, site-fixer, parser-doctor, issue-worker, process-doctor: timeout- (#491) ([5bb5cf1](https://github.com/casper-assistant-ai/alerty-pl/commit/5bb5cf1))
- **workflows:** process-retro, daily-status: timeout-minutes +10 (#480) ([a9818aa](https://github.com/casper-assistant-ai/alerty-pl/commit/a9818aa))
- **workflows:** agent-pr-gate.yml: Dependabot may update the dashboard lock file (#474) ([c989c36](https://github.com/casper-assistant-ai/alerty-pl/commit/c989c36))
- **workflows:** daily-status, parser-doctor, process-retro, process-doctor, agent-coach: timeout-minutes + (#471) ([05f6853](https://github.com/casper-assistant-ai/alerty-pl/commit/05f6853))

### chore

- **process:** ledger the NIM timeouts, rule the +10 limit raise (#492) ([ad7e39d](https://github.com/casper-assistant-ai/alerty-pl/commit/ad7e39d))
- **process:** ledger the activation engine-crash wave and its rule (#479) ([c4ff458](https://github.com/casper-assistant-ai/alerty-pl/commit/c4ff458))

## 1.37.7 (2026-12-13)

### fix

- **process:** a workflow dev-task is the issue-worker's ([d958939](https://github.com/casper-assistant-ai/alerty-pl/commit/d958939))

### test

- **map:** node tests for the «24 h» and «Live» alert selection, moved to common.js (#459) ([ae6d3f7](https://github.com/casper-assistant-ai/alerty-pl/commit/ae6d3f7))

### chore

- **agents:** run on NVIDIA NIM with no human in the loop ([957e351](https://github.com/casper-assistant-ai/alerty-pl/commit/957e351))

## 1.37.6 (2026-12-13)

### fix

- **analytics:** use Poland's calendar for period and time-chart bins (#456) ([c563968](https://github.com/casper-assistant-ai/alerty-pl/commit/c563968))

### test

- **shelters:** node tests for shelter navigation links and walking/driving switch (#458) ([d6c6097](https://github.com/casper-assistant-ai/alerty-pl/commit/d6c6097))
- **porownaj:** test side picker and comparison URL in node (#451) ([d6d75a2](https://github.com/casper-assistant-ai/alerty-pl/commit/d6d75a2))
- **changelog:** test release bump badges and change groups in common.js (#447) ([a6e53f8](https://github.com/casper-assistant-ai/alerty-pl/commit/a6e53f8))

### chore

- **process:** retro 2026-12-13, dev share 47% (#455) ([7e87120](https://github.com/casper-assistant-ai/alerty-pl/commit/7e87120))
- **process:** ledger read of 2026-12-13 (#457) ([0f86b84](https://github.com/casper-assistant-ai/alerty-pl/commit/0f86b84))
- **process:** retro 2026-12-12, dev share 45% (#450) ([4e11bda](https://github.com/casper-assistant-ai/alerty-pl/commit/4e11bda))
- **process:** ledger of 12-12 04:21 UTC, mark 5 met rows fixed (#448) ([215e1b8](https://github.com/casper-assistant-ai/alerty-pl/commit/215e1b8))

## 1.37.5 (2026-12-12)

### fix

- **process:** the queue leaves a site-error issue to the Site check while its report is the live service alone (#437) ([8b2ac33](https://github.com/casper-assistant-ai/alerty-pl/commit/8b2ac33))

### ci

- **workflows:** security-fixer: a dependency update is for Casper, never a PR (prompt) (#441) ([b764baf](https://github.com/casper-assistant-ai/alerty-pl/commit/b764baf))

### chore

- **process:** ledger of 12-11 23:55 UTC, end #438 after #440 and #441 landed (#443) ([607e04f](https://github.com/casper-assistant-ai/alerty-pl/commit/607e04f))

## 1.37.4 (2026-12-11)

### fix

- **analytics:** the hour chart counts each alert in the hour Poland had, whatever the visitor's clock (#439) ([33f4771](https://github.com/casper-assistant-ai/alerty-pl/commit/33f4771))

### test

- **map:** the view in the URL and the comparison link run under node (#435) ([1050112](https://github.com/casper-assistant-ai/alerty-pl/commit/1050112))
- **map:** run the incursion routes' geometry under node (#428) ([e2642c5](https://github.com/casper-assistant-ai/alerty-pl/commit/e2642c5))
- **gate:** pin the hooks-off export and main's restore of security audit #415 (#432) ([96fba25](https://github.com/casper-assistant-ai/alerty-pl/commit/96fba25))

### chore

- **process:** ledger of 2026-12-11 and the rule on protected files (#440) ([d50af28](https://github.com/casper-assistant-ai/alerty-pl/commit/d50af28))
- **process:** ledger of 12-10: the quota's 429 at turn 69 and the dropped crons (#427) ([dc2a77d](https://github.com/casper-assistant-ai/alerty-pl/commit/dc2a77d))
- **process:** retro 2026-12-11, dev share 41% (#434) ([92e3482](https://github.com/casper-assistant-ai/alerty-pl/commit/92e3482))
- **process:** ledger of 12-10: the auditor's 529 on a late schedule, a retry after the overload hours (#410) ([6884786](https://github.com/casper-assistant-ai/alerty-pl/commit/6884786))
- **process:** ledger of 12-10: the retro's run died on a 529 mid-run (#416) ([c289cc3](https://github.com/casper-assistant-ai/alerty-pl/commit/c289cc3))

## 1.37.3 (2026-12-10)

### fix

- **site:** the site check starts Chrome again when it gave no DevTools address in time (#413) ([822a32b](https://github.com/casper-assistant-ai/alerty-pl/commit/822a32b))
- **map:** honour reduced motion in the place search and lift two contrasts to AA (#420) ([95fdb51](https://github.com/casper-assistant-ai/alerty-pl/commit/95fdb51))
- **site:** the launch-area tooltip of a raid is an element; the texts of the incursions hold no markup (#424) ([d65301d](https://github.com/casper-assistant-ai/alerty-pl/commit/d65301d))

### test

- **history:** the archive's filter gets a node test (a powiat counts as on the map) (#425) ([88fbd2c](https://github.com/casper-assistant-ai/alerty-pl/commit/88fbd2c))

### chore

- **process:** retro 2026-12-10, dev share 43% (#419) ([743e4b9](https://github.com/casper-assistant-ai/alerty-pl/commit/743e4b9))

## 1.37.2 (2026-12-09)

### fix

- **process:** should_kick() starts no run after an improvement PR (#406) ([9e8d594](https://github.com/casper-assistant-ai/alerty-pl/commit/9e8d594))

### test

- **shelters:** node tests for the nearest-shelter search, moved into common.js (#404) ([8246454](https://github.com/casper-assistant-ai/alerty-pl/commit/8246454))

### chore

- **process:** ledger of 2026-12-09 and the rule on an answered health issue (#403) ([c9f14fd](https://github.com/casper-assistant-ai/alerty-pl/commit/c9f14fd))

## 1.37.1 (2026-12-09)

### fix

- **parser:** boil-water notices do not end a water alert (#401) ([177762d](https://github.com/casper-assistant-ai/alerty-pl/commit/177762d))

### ci

- **workflows:** pr-fixer.md: take over a review-PR patch and fix no-fix wording (#400) ([48cd92e](https://github.com/casper-assistant-ai/alerty-pl/commit/48cd92e))

### chore

- **process:** ledger 2026-12-08, ASCII-diff rule and weekly-builder gate skips (#397) ([5bde940](https://github.com/casper-assistant-ai/alerty-pl/commit/5bde940))

## 1.37.0 (2026-12-08)

### feat

- **site-check:** the report names the part of the live service that is down (#392) ([1ea2959](https://github.com/casper-assistant-ai/alerty-pl/commit/1ea2959))

### fix

- **analytics:** count a period's alerts by their span, as the map does (#387) ([33b4b87](https://github.com/casper-assistant-ai/alerty-pl/commit/33b4b87))
- **process:** the queue hands the issue-worker no dev-task its PR cannot carry (#390) ([c5b4406](https://github.com/casper-assistant-ai/alerty-pl/commit/c5b4406))
- **notify:** a silent service disables its controls and a hung request ends (#382) ([c75de24](https://github.com/casper-assistant-ai/alerty-pl/commit/c75de24))

### chore

- **process:** retro 2026-12-08, dev share 35% (#386) ([1f8a266](https://github.com/casper-assistant-ai/alerty-pl/commit/1f8a266))
- **process:** ledger of 12-08: the retro retry built, the pr-fixer patch filed anew and checked (#389) ([e619648](https://github.com/casper-assistant-ai/alerty-pl/commit/e619648))

## 1.36.7 (2026-12-07)

### fix

- **site:** ask the Pages copy together with the live service, so a first view of an outage paints in 400 ms (#381) ([fbb4149](https://github.com/casper-assistant-ai/alerty-pl/commit/fbb4149))

### test

- **gate:** pin the gate's own HOME, the reset tree and the rename-safe file list (#377) ([1299746](https://github.com/casper-assistant-ai/alerty-pl/commit/1299746))

## 1.36.6 (2026-12-07)

### fix

- **process:** retro asks a refused read again, and the report keeps a script's own error line (#378) ([157d222](https://github.com/casper-assistant-ai/alerty-pl/commit/157d222))

### ci

- **workflows:** test-improver: send the PR by the clock, read nothing under process/ (prompt text) (#366) ([7fcbadc](https://github.com/casper-assistant-ai/alerty-pl/commit/7fcbadc))

### chore

- **process:** retro 2026-12-06, dev share 30% (#370) ([27db55a](https://github.com/casper-assistant-ai/alerty-pl/commit/27db55a))
- **process:** ledger of 2026-12-06 22:56 UTC, a refused PR for the ledger and a rule for the issue-worker (#376) ([c48eddb](https://github.com/casper-assistant-ai/alerty-pl/commit/c48eddb))
- **process:** ledger of 2026-12-06 19:23 UTC: the silent row fixed, a recheck row opened (#371) ([f0c6ab0](https://github.com/casper-assistant-ai/alerty-pl/commit/f0c6ab0))

## 1.36.5 (2026-12-06)

### fix

- **parser:** split the «Aktualizacja!» headings and date a drill's window to its named day (#367) ([364f0ea](https://github.com/casper-assistant-ai/alerty-pl/commit/364f0ea))

### ci

- **workflows:** test-improver: timeout-minutes 20 → 30 (#365) ([cf1ca08](https://github.com/casper-assistant-ai/alerty-pl/commit/cf1ca08))

### chore

- **process:** ledger of 2026-12-06 17:49 UTC: the test improver (#364) ([fe0021b](https://github.com/casper-assistant-ai/alerty-pl/commit/fe0021b))
- **process:** ledger of 2026-12-06: the issue-worker's first step on a refused API call (#362) ([f484c30](https://github.com/casper-assistant-ai/alerty-pl/commit/f484c30))

## 1.36.4 (2026-12-06)

### fix

- **parser:** a negated «nadaje się do spożycia» no longer ends a water alert (#355) ([8dab6ee](https://github.com/casper-assistant-ai/alerty-pl/commit/8dab6ee))

### docs

- **agents:** two learned rules for builders: a merge the policy refuses, a PR that edits AGENTS.md (#358) ([349eba3](https://github.com/casper-assistant-ai/alerty-pl/commit/349eba3))

## 1.36.3 (2026-12-06)

### fix

- **security:** the security-fixer's PRs are known by their footer and author, never by title (#354) ([3c237d0](https://github.com/casper-assistant-ai/alerty-pl/commit/3c237d0))

## 1.36.2 (2026-12-06)

### fix

- **agents:** a run the quota gate skipped does not recover a health issue (#353) ([e98a8c4](https://github.com/casper-assistant-ai/alerty-pl/commit/e98a8c4))
- **parser:** a city in any case, a voivodeship before a hyphen and the voivodeship's name is not a powiat (#351) ([d616fca](https://github.com/casper-assistant-ai/alerty-pl/commit/d616fca))

## 1.36.1 (2026-12-05)

### fix

- **process:** agent_failures asks a refused request again and names a listing it could not read (#350) ([4ed913a](https://github.com/casper-assistant-ai/alerty-pl/commit/4ed913a))

### chore

- **process:** ledger of 2026-12-02: the PR gate ran for the last time on 12-01; silent row, one item (#327) ([28a6c4b](https://github.com/casper-assistant-ai/alerty-pl/commit/28a6c4b))

## 1.36.0 (2026-12-05)

### feat

- **agents:** agent-health starts a scheduled agent workflow whose last run is old too (#344) ([313e22c](https://github.com/casper-assistant-ai/alerty-pl/commit/313e22c))

### fix

- **parser:** zła jakość powietrza is weather whatever its title says (#348) ([1649916](https://github.com/casper-assistant-ai/alerty-pl/commit/1649916))

### ci

- **workflows:** pr-reviewer: one review per PR a run (#345) ([68a57a2](https://github.com/casper-assistant-ai/alerty-pl/commit/68a57a2))

### chore

- **process:** ledger of 12-05: one review per PR a run, a take-this-first item, a job without a runner (#346) ([f7fcc3d](https://github.com/casper-assistant-ai/alerty-pl/commit/f7fcc3d))

## 1.35.0 (2026-12-04)

### feat

- **agents:** agent-health starts Update data and the gate when their last run is old (#340) ([24716bf](https://github.com/casper-assistant-ai/alerty-pl/commit/24716bf))

### refactor

- **site:** canvasLayer, the Esri grey canvas, moves to common.js with a node test (#335) ([01912fc](https://github.com/casper-assistant-ai/alerty-pl/commit/01912fc))
- **site:** the pages take fmtISO from common.js; applyI18n translates the data-i18n-tip titles (#324) ([641a273](https://github.com/casper-assistant-ai/alerty-pl/commit/641a273))

### test

- **site:** the site check opens powiadomienia.html in Polish; a test keeps every page of docs/ in PL, EN and UK (#318) ([3ec4c29](https://github.com/casper-assistant-ai/alerty-pl/commit/3ec4c29))

### chore

- **process:** ledger of 2026-12-01: recheck and gate-skip rows met, no failed run since 11-30 (#325) ([a43e79e](https://github.com/casper-assistant-ai/alerty-pl/commit/a43e79e))
- **process:** retro 2026-12-01, dev share 47% (#323) ([08dbc3c](https://github.com/casper-assistant-ai/alerty-pl/commit/08dbc3c))
- **process:** the doctor's own step died on a refused API call: ledger row, two reliability items (#319) ([dee6421](https://github.com/casper-assistant-ai/alerty-pl/commit/dee6421))

## 1.34.0 (2026-11-30)

### feat

- **site:** the map opens today in the Live view (#315) ([c1155e8](https://github.com/casper-assistant-ai/alerty-pl/commit/c1155e8))

## 1.33.1 (2026-11-30)

### fix

- **process:** agent-health leaves needs-casper issues out of the doctor's recheck (#311) ([7473afa](https://github.com/casper-assistant-ai/alerty-pl/commit/7473afa))

### test

- **agents:** pin the bounds of the Learned rules block in AGENTS.md (#308) ([3f332f1](https://github.com/casper-assistant-ai/alerty-pl/commit/3f332f1))

### chore

- **process:** ledger of the 11:40 report: stale-base and metadata rows fixed, first gate-skip re-run (#312) ([077733e](https://github.com/casper-assistant-ai/alerty-pl/commit/077733e))

## 1.33.0 (2026-11-30)

### feat

- **site:** a Live view beside 24 h on the map (#314) ([0acd45b](https://github.com/casper-assistant-ai/alerty-pl/commit/0acd45b))

## 1.32.2 (2026-11-30)

### fix

- **site:** the 24 h map paints the alerts of the last 24 hours, not only the ones on now (#306) ([2a54579](https://github.com/casper-assistant-ai/alerty-pl/commit/2a54579))

### chore

- **process:** the ledger of the 04:56 report: the recheck row, the kept gh line (#305) ([b4a819a](https://github.com/casper-assistant-ai/alerty-pl/commit/b4a819a))

## 1.32.1 (2026-11-30)

### fix

- **process:** known_patterns() reads a scoped ledger row by its leading word (#304) ([52310cc](https://github.com/casper-assistant-ai/alerty-pl/commit/52310cc))

### chore

- **process:** the ledger of the 20:24 report, engine-crash under its bare signature (#303) ([5e9a878](https://github.com/casper-assistant-ai/alerty-pl/commit/5e9a878))

## 1.32.0 (2026-11-29)

### feat

- **process:** the failures report keeps the error line of a step that failed before the CLI (#301) ([36988db](https://github.com/casper-assistant-ai/alerty-pl/commit/36988db))

### fix

- **site:** the site check forgets a remembered silent service before every page view (#300) ([6080718](https://github.com/casper-assistant-ai/alerty-pl/commit/6080718))
- **site:** the live line of the site check names every failure with its own count of views (#302) ([eeb1c0a](https://github.com/casper-assistant-ai/alerty-pl/commit/eeb1c0a))

## 1.31.15 (2026-11-29)

### fix

- **site:** the notifications page gives up on a silent /config after the strip's wait (#298) ([2bb1ef9](https://github.com/casper-assistant-ai/alerty-pl/commit/2bb1ef9))

### chore

- **process:** ledger of 11-29: two one-off gh listing failures, PR #292 lost to its own title (#299) ([d3b47a1](https://github.com/casper-assistant-ai/alerty-pl/commit/d3b47a1))

## 1.31.14 (2026-11-29)

### fix

- **site:** after a silent live service, the next page views read the Pages copy at once (#289) ([7734e3c](https://github.com/casper-assistant-ai/alerty-pl/commit/7734e3c))

## 1.31.13 (2026-11-29)

### fix

- **agent-retry:** start again a run the quota gate skipped (#286) ([edee672](https://github.com/casper-assistant-ai/alerty-pl/commit/edee672))
- **site:** follow the Telegram link only over https; h() refuses a script-scheme href or src (#290) ([8f97972](https://github.com/casper-assistant-ai/alerty-pl/commit/8f97972))

### test

- **parser:** alert pages of 24.11, 23.11 and 17.10 with the parser bugs they show (#287) ([785f95f](https://github.com/casper-assistant-ai/alerty-pl/commit/785f95f))

### ci

- **workflows:** update.yml: a second cron line five minutes after each slot, so a dropped slot is covered (#283) ([75b3c94](https://github.com/casper-assistant-ai/alerty-pl/commit/75b3c94))

## 1.31.12 (2026-11-29)

### fix

- **parser:** a new alert whose page gov.pl gets wrong is skipped, not the run (#281) ([2ef8805](https://github.com/casper-assistant-ai/alerty-pl/commit/2ef8805))

### chore

- **process:** ledger of 11-29: no failed run in 45 hours, two more dailies lost to the quota gate (#280) ([a498de4](https://github.com/casper-assistant-ai/alerty-pl/commit/a498de4))

## 1.31.11 (2026-11-29)

### fix

- **site:** wait for the Esri Wayback list before judging a view on that base (#279) ([bb99969](https://github.com/casper-assistant-ai/alerty-pl/commit/bb99969))

## 1.31.10 (2026-11-29)

### fix

- **parser:** try the trailing-slash address when gov.pl 301s an alert to its home page (#277) ([4566f00](https://github.com/casper-assistant-ai/alerty-pl/commit/4566f00))

## 1.31.9 (2026-11-28)

### fix

- **site:** name a missing stylesheet in the mobile audit instead of its tap-target lines (#276) ([87d63af](https://github.com/casper-assistant-ai/alerty-pl/commit/87d63af))

## 1.31.8 (2026-11-28)

### fix

- **site:** hold the browser's own ERR_CERT_VERIFIER_CHANGED apart in the site check (#274) ([a3eca74](https://github.com/casper-assistant-ai/alerty-pl/commit/a3eca74))

### docs

- **site:** name server/core.py and shared/zai.md in the notes (#275) ([4748c4f](https://github.com/casper-assistant-ai/alerty-pl/commit/4748c4f))

### chore

- **process:** ledger of 11-28: no failed run in 26 h, holes 11 to 15 as gate-skips, re-run rows fixed (#273) ([85284b8](https://github.com/casper-assistant-ai/alerty-pl/commit/85284b8))

## 1.31.7 (2026-11-27)

### fix

- **site:** the site check waits for a strip that is still loading (#272) ([d5934a3](https://github.com/casper-assistant-ai/alerty-pl/commit/d5934a3))

## 1.31.6 (2026-11-27)

### fix

- **process:** count a failed run that is being re-run by its first attempt (#259) ([c52e0d1](https://github.com/casper-assistant-ai/alerty-pl/commit/c52e0d1))
- **site:** getJSON asks a dropped data request once more before the page gives up (#269) ([ef41050](https://github.com/casper-assistant-ai/alerty-pl/commit/ef41050))

### ci

- **agents:** z.ai quota gate before every agent run, staggered retries ([d71a240](https://github.com/casper-assistant-ai/alerty-pl/commit/d71a240))

### chore

- **process:** quota windows eight to ten, the gate-skip row and its item, a shorter rule 5 (#270) ([f1be1c9](https://github.com/casper-assistant-ai/alerty-pl/commit/f1be1c9))

## 1.31.5 (2026-11-27)

### fix

- **process:** agent_failures names the 429 [1308] quota line provider-overload (#257) ([04a7e34](https://github.com/casper-assistant-ai/alerty-pl/commit/04a7e34))

### ci

- **workflows:** issue-worker.md: the site-fixer's open PR makes a site-error issue in work; one more look  (#253) ([acfc7fb](https://github.com/casper-assistant-ai/alerty-pl/commit/acfc7fb))

## 1.31.4 (2026-11-27)

### fix

- **site:** the copy on Pages gets a wait of its own and a second request when it stays silent (#246) ([518f77b](https://github.com/casper-assistant-ai/alerty-pl/commit/518f77b))

### chore

- **process:** one quota row in the ledger, a rule for the doctor's own PR (#244) ([7abd614](https://github.com/casper-assistant-ai/alerty-pl/commit/7abd614))

## 1.31.3 (2026-11-26)

### fix

- **map:** the map draws before the live service answers (#231) ([00b99ba](https://github.com/casper-assistant-ai/alerty-pl/commit/00b99ba))
- **site:** the strip waits 2.5 s for the live service, the site check names its own files (#230) ([6d23d95](https://github.com/casper-assistant-ai/alerty-pl/commit/6d23d95))

### docs

- bring README.md and AGENTS.md up to date (#227) ([6b33fd0](https://github.com/casper-assistant-ai/alerty-pl/commit/6b33fd0))

### chore

- **process:** ledger of 11-26: PR #228 shut by the protected AGENTS.md, quota windows five and six (#236) ([0fa4c46](https://github.com/casper-assistant-ai/alerty-pl/commit/0fa4c46))
- **process:** retro 2026-11-26, dev share 54% (#226) ([31fc8e0](https://github.com/casper-assistant-ai/alerty-pl/commit/31fc8e0))

## 1.31.2 (2026-11-26)

### fix

- **site-fixer:** trust github-actions[bot] issues in the GitHub guard policy ([34f9640](https://github.com/casper-assistant-ai/alerty-pl/commit/34f9640))

### docs

- **readme:** rewrite for visitors after the WAW Tech 2026 workshop ([fd547ed](https://github.com/casper-assistant-ai/alerty-pl/commit/fd547ed))

### ci

- **agents:** back to claude + glm-5.4 on z.ai after the quota reset ([56d363b](https://github.com/casper-assistant-ai/alerty-pl/commit/56d363b))

## 1.31.1 (2026-11-26)

### fix

- **workflow-maintainer:** close a review PR that no longer rebases, and the issue the reviewer refused ([621810c](https://github.com/casper-assistant-ai/alerty-pl/commit/621810c))

### ci

- **gate:** run the checks on the merge of the PR head and main ([92ad641](https://github.com/casper-assistant-ai/alerty-pl/commit/92ad641))
- **issue-worker:** noop on an issue not its to work; run pr_rules check --worktree before the push ([b9aad6e](https://github.com/casper-assistant-ai/alerty-pl/commit/b9aad6e))

### chore

- **process:** retro 2026-11-26, dev share 56% (#221) ([2117c56](https://github.com/casper-assistant-ai/alerty-pl/commit/2117c56))

## 1.31.0 (2026-11-26)

### feat

- **cao:** add the optimization campaign (gh-cao v0.2.5) in review mode ([586832e](https://github.com/casper-assistant-ai/alerty-pl/commit/586832e))

### docs

- **talks:** add WAW Tech 2026 workshop slides (PPTX and PDF) ([f1ab6b7](https://github.com/casper-assistant-ai/alerty-pl/commit/f1ab6b7))

### ci

- **agents:** run every z.ai agent on Copilot until the quota resets ([0ab933e](https://github.com/casper-assistant-ai/alerty-pl/commit/0ab933e))

### chore

- **cao:** drop the token-auditor from the optimization package manifest ([f8c748b](https://github.com/casper-assistant-ai/alerty-pl/commit/f8c748b))
- **cao:** drop the optimization token-auditor worker ([f33bf17](https://github.com/casper-assistant-ai/alerty-pl/commit/f33bf17))
- **process:** ledger of 11-26: the reviewer's second timeout, the doctor near its limit (#212) ([18bde7c](https://github.com/casper-assistant-ai/alerty-pl/commit/18bde7c))

## 1.30.4 (2026-11-26)

### fix

- **agents:** a crash of the step-summary renderer no longer fails the agent run ([1c73b77](https://github.com/casper-assistant-ai/alerty-pl/commit/1c73b77))

### ci

- **agents:** run the queue agents on Copilot until the z.ai quota resets ([886374b](https://github.com/casper-assistant-ai/alerty-pl/commit/886374b))

## 1.30.3 (2026-11-26)

### fix

- **retro:** the queue counts only a PR that closes an issue or names it in its title (#208) ([8b38ad5](https://github.com/casper-assistant-ai/alerty-pl/commit/8b38ad5))
- **site:** Content-Security-Policy on every page (#202) ([fd505ae](https://github.com/casper-assistant-ai/alerty-pl/commit/fd505ae))

### ci

- **workflows:** process-doctor: timeout-minutes 25 -> 35 (#211) ([91b144a](https://github.com/casper-assistant-ai/alerty-pl/commit/91b144a))

## 1.30.2 (2026-11-26)

### fix

- **map:** an unknown ?podklad= value keeps the default base (#206) ([d0eb499](https://github.com/casper-assistant-ai/alerty-pl/commit/d0eb499))

### chore

- **process:** ledger of 11-26: quota, stale base, fan-out; rules for title, clock, auditor, fixer (#197) ([6ae099c](https://github.com/casper-assistant-ai/alerty-pl/commit/6ae099c))

## 1.30.1 (2026-11-26)

### fix

- **changelog:** the lint names a PR title that the tooling cut, with its length and where the cut fell (#198) ([c15377f](https://github.com/casper-assistant-ai/alerty-pl/commit/c15377f))

### docs

- **agents:** keep only judgment rules; list what the checks enforce ([f714254](https://github.com/casper-assistant-ai/alerty-pl/commit/f714254))
- **agents:** every correction becomes a test, a lint rule or a CodeQL query first ([2d45139](https://github.com/casper-assistant-ai/alerty-pl/commit/2d45139))

### test

- **gate:** pin that the PR's own code runs without the gate's token (#194) ([820ab3b](https://github.com/casper-assistant-ai/alerty-pl/commit/820ab3b))

### ci

- **workflows:** security-auditor: timeout-minutes 40 -> 60 (#196) ([a204d63](https://github.com/casper-assistant-ai/alerty-pl/commit/a204d63))
- **rules:** check the code-checkable AGENTS.md rules in CI and the gate ([6379a68](https://github.com/casper-assistant-ai/alerty-pl/commit/6379a68))
- **gate:** the PR's own code runs without the gate's write token ([847d34d](https://github.com/casper-assistant-ai/alerty-pl/commit/847d34d))
- **issue-worker:** one queue for all runs, and report links without temporary IDs ([2922803](https://github.com/casper-assistant-ai/alerty-pl/commit/2922803))
- **update:** push the data commit with its own deploy key, which the CodeQL ruleset lets through ([6ba4c74](https://github.com/casper-assistant-ai/alerty-pl/commit/6ba4c74))
- **gate:** wait for every CodeQL run on the head before trusting the check ([df9eecc](https://github.com/casper-assistant-ai/alerty-pl/commit/df9eecc))
- **codeql:** the Leaflet query is high severity, like CodeQL's own js/xss, so its alert fails the check ([f2242af](https://github.com/casper-assistant-ai/alerty-pl/commit/f2242af))
- **codeql:** advanced setup with the repository's own queries; a PR with a new alert is not merged ([f92229e](https://github.com/casper-assistant-ai/alerty-pl/commit/f92229e))
- **lint:** ruff for Python and ESLint for JavaScript in CI, the existing findings fixed ([c5ac0a9](https://github.com/casper-assistant-ai/alerty-pl/commit/c5ac0a9))
- **issue-worker:** let its PR change README.md, as allowed-files says ([f3fdfdd](https://github.com/casper-assistant-ai/alerty-pl/commit/f3fdfdd))

### chore

- **process:** rules for the reviewer and the auditor, the third quota window in the ledger (#201) ([611e58c](https://github.com/casper-assistant-ai/alerty-pl/commit/611e58c))

## 1.30.0 (2026-11-25)

### feat

- **map:** Copernicus Sentinel-2 (10 m, true colour) under the map, the clearest day of the period or the nearest clear one ([9cf0718](https://github.com/casper-assistant-ai/alerty-pl/commit/9cf0718))

### ci

- **gate:** bind dashboard/ to the PR footer and the verdict to a PR review; pr-fixer pushes only ALLOWED ([c004808](https://github.com/casper-assistant-ai/alerty-pl/commit/c004808))

### chore

- **process:** count a failed run that is being re-run (#162) ([1ed2fdc](https://github.com/casper-assistant-ai/alerty-pl/commit/1ed2fdc))

## 1.29.1 (2026-11-25)

### fix

- **map:** a found address reads «Grunwaldzka 1, Stare Miasto, Kłodzko», with its town ([3150a49](https://github.com/casper-assistant-ai/alerty-pl/commit/3150a49))

## 1.29.0 (2026-11-25)

### feat

- **map:** find a place by address, postal code or coordinates (OpenStreetMap Nominatim) ([5439492](https://github.com/casper-assistant-ai/alerty-pl/commit/5439492))

### ci

- **workflows:** agent-dispatch, daily-status, parser-doctor: out of the 529 hours and the first quota hole (#161) ([a70a0cb](https://github.com/casper-assistant-ai/alerty-pl/commit/a70a0cb))

## 1.28.1 (2026-11-25)

### fix

- **agent-retry:** re-run only the newest failed run of one queue agent ([5b3dcca](https://github.com/casper-assistant-ai/alerty-pl/commit/5b3dcca))

### ci

- **issue-worker:** reports end in the run that reads them; start the worker when new work waits ([e6be563](https://github.com/casper-assistant-ai/alerty-pl/commit/e6be563))
- **agents:** re-run agent runs that a z.ai 429 or 529 ended with nothing sent ([acdc42a](https://github.com/casper-assistant-ai/alerty-pl/commit/acdc42a))

## 1.28.0 (2026-11-25)

### feat

- **site:** skip link on every page, theme-color meta and SVG chevrons on the period control (#157) ([01ab078](https://github.com/casper-assistant-ai/alerty-pl/commit/01ab078))

## 1.27.2 (2026-11-25)

### fix

- **map:** ask again for the Wayback release list before the page fails (#156) ([e10b1b7](https://github.com/casper-assistant-ai/alerty-pl/commit/e10b1b7))

### ci

- **workflows:** site-designer: bound the reading, send by turn 40 (#154) ([0c5aaa1](https://github.com/casper-assistant-ai/alerty-pl/commit/0c5aaa1))
- **workflows:** the maintainer also runs after Agent health and the PR reviewer ([c0e467c](https://github.com/casper-assistant-ai/alerty-pl/commit/c0e467c))

### chore

- **process:** quota twice a day, 429 [1302], site-designer bound (#153) ([a37a21c](https://github.com/casper-assistant-ai/alerty-pl/commit/a37a21c))

## 1.27.1 (2026-11-25)

### fix

- **site:** build Leaflet tooltip content with h(), never a string of data (#148) ([dc7b46a](https://github.com/casper-assistant-ai/alerty-pl/commit/dc7b46a))

### ci

- **workflows:** update.yml: stage docs/data/meta.json with a data change (#149) ([65e58a9](https://github.com/casper-assistant-ai/alerty-pl/commit/65e58a9))
- **workflows:** agent-pr-gate: stop starting the reviewer and the fixer while the provider refuses them (#138) ([073bbce](https://github.com/casper-assistant-ai/alerty-pl/commit/073bbce))
- **workflows:** the maintainer makes its label idempotently ([318918c](https://github.com/casper-assistant-ai/alerty-pl/commit/318918c))
- **workflows:** the maintainer closes review PRs through the API and labels before it needs to ([5ed2835](https://github.com/casper-assistant-ai/alerty-pl/commit/5ed2835))
- **workflows:** the maintainer retries GitHub writes and takes up a review left without a result ([e3c7b86](https://github.com/casper-assistant-ai/alerty-pl/commit/e3c7b86))
- **workflows:** the maintainer lands prompts only after review and never scripts (#146) ([8e31ed8](https://github.com/casper-assistant-ai/alerty-pl/commit/8e31ed8))
- **workflows:** the maintainer starts the process-doctor after a refused patch ([5d57a2e](https://github.com/casper-assistant-ai/alerty-pl/commit/5d57a2e))
- **workflows:** the maintainer approves CI on its own review PRs ([f6ab25d](https://github.com/casper-assistant-ai/alerty-pl/commit/f6ab25d))
- **workflows:** site-designer: name the allowed files and the pinned tests, run the node suite before the  (#142) ([54e5087](https://github.com/casper-assistant-ai/alerty-pl/commit/54e5087))
- **workflows:** process-retro: timeout-minutes 25 -> 35 (#132) ([780e973](https://github.com/casper-assistant-ai/alerty-pl/commit/780e973))
- **workflows:** daily-status, parser-doctor, process-retro, process-doctor, test-improver, agent-coach, se (#131) ([263c53c](https://github.com/casper-assistant-ai/alerty-pl/commit/263c53c))
- **workflows:** security-auditor: weekly run at 12:08 UTC, outside the hours z.ai answers 529 (#119) ([ca87653](https://github.com/casper-assistant-ai/alerty-pl/commit/ca87653))
- **workflows:** region-keeper: bound the run, noop on an empty list, 30 minutes (#113) ([a704ac9](https://github.com/casper-assistant-ai/alerty-pl/commit/a704ac9))
- **workflows:** land workflow-change issues with no human (Workflow maintainer) ([98c4525](https://github.com/casper-assistant-ai/alerty-pl/commit/98c4525))

## 1.27.0 (2026-11-25)

### feat

- **site:** changes page in PL/EN/UK, first visit follows the browser's language, site check in all three languages (#58) ([7efe1ae](https://github.com/casper-assistant-ai/alerty-pl/commit/7efe1ae))
- **site:** shelters and notifications pages in PL/EN/UK (#58) ([0bc27cf](https://github.com/casper-assistant-ai/alerty-pl/commit/0bc27cf))
- **site:** history and analytics pages in PL/EN/UK (#58) ([a52984c](https://github.com/casper-assistant-ai/alerty-pl/commit/a52984c))
- **site:** map and compare pages in PL/EN/UK, RCB rows marked as the original Polish message (#58) ([23ea054](https://github.com/casper-assistant-ai/alerty-pl/commit/23ea054))

## 1.26.0 (2026-11-25)

### feat

- **site:** shared texts in PL/EN/UK: categories, months, regions, durations, status strip, toasts (#58) ([5678315](https://github.com/casper-assistant-ai/alerty-pl/commit/5678315))

## 1.25.0 (2026-11-25)

### feat

- **site:** per-page dictionaries (i18nAdd), tn() plural forms and loc() for PL/EN/UK (#58) ([427df49](https://github.com/casper-assistant-ai/alerty-pl/commit/427df49))

### chore

- **process:** rule for the site-designer's refused patch, ledger of 7 days (#143) ([111a2da](https://github.com/casper-assistant-ai/alerty-pl/commit/111a2da))

## 1.24.1 (2026-11-25)

### fix

- **site:** header source link is a 26 px tap target on phones (#141) ([1e374a0](https://github.com/casper-assistant-ai/alerty-pl/commit/1e374a0))

## 1.24.0 (2026-11-25)

### feat

- **site:** PL/EN/UK base — dictionaries, t() in common.js, language switcher, shared chrome (#128) ([8172103](https://github.com/casper-assistant-ai/alerty-pl/commit/8172103))

### chore

- **process:** the 429 quota outage of 11-25: a rule, a ledger row for the gate's loop, a classifier item (#137) ([cd04f0d](https://github.com/casper-assistant-ai/alerty-pl/commit/cd04f0d))
- **process:** retro 2026-11-25, dev share 66% (#126) ([a7cbc4e](https://github.com/casper-assistant-ai/alerty-pl/commit/a7cbc4e))
- **deps:** drop the temporary Dependabot entry for the dependabot-test branch ([5c71f12](https://github.com/casper-assistant-ai/alerty-pl/commit/5c71f12))

## 1.23.7 (2026-11-25)

### fix

- **site:** send plain-http visitors to https (notifications failed on CORS) ([06d6ff6](https://github.com/casper-assistant-ai/alerty-pl/commit/06d6ff6))
- **parser:** keep one record per alert when gov.pl lists it twice (#123) ([36ff77c](https://github.com/casper-assistant-ai/alerty-pl/commit/36ff77c))

### docs

- **readme:** owner and Dependabot PRs go through the agents' pipeline (#129) ([4543beb](https://github.com/casper-assistant-ai/alerty-pl/commit/4543beb))

### ci

- **pipeline:** put the owner's PRs and Dependabot's PRs through the agents' pipeline ([b7c73ac](https://github.com/casper-assistant-ai/alerty-pl/commit/b7c73ac))

### chore

- **process:** ledger of 7 days: PR #118 on main, the 11-25 529 against the fallback models, the retro at 95% of its limit (#130) ([3c46d46](https://github.com/casper-assistant-ai/alerty-pl/commit/3c46d46))

## 1.23.6 (2026-11-25)

### fix

- **retro:** retry a GitHub API 403 or 429 once and fail with one clear line (#120) ([3e2ce15](https://github.com/casper-assistant-ai/alerty-pl/commit/3e2ce15))

### chore

- **process:** rules for outputs sent before a 529 and the region-keeper bound, ledger of 7 days (#118) ([7b12da2](https://github.com/casper-assistant-ai/alerty-pl/commit/7b12da2))

## 1.23.5 (2026-11-24)

### fix

- **process:** name step-limit timeouts and drop the handler mirror in agent_failures (#112) ([7f814c6](https://github.com/casper-assistant-ai/alerty-pl/commit/7f814c6))

## 1.23.4 (2026-11-24)

### fix

- **agent-health:** recheck agents with open issues on every workflow_run event; the :17/:47 schedule is often skipped for hours ([6be9149](https://github.com/casper-assistant-ai/alerty-pl/commit/6be9149))

## 1.23.3 (2026-11-24)

### fix

- **map:** take the FIRMS fires from GIBS WMS again; WMTS served no FIRMS tile (#100) (#106) ([7627b70](https://github.com/casper-assistant-ai/alerty-pl/commit/7627b70))

### chore

- **process:** rules for the site-fixer timeouts and the pr-fixer patch size, ledger of 7 days (#108) ([88ce945](https://github.com/casper-assistant-ai/alerty-pl/commit/88ce945))

## 1.23.2 (2026-11-24)

### fix

- **agents:** agent-health keeps the process-doctor's closures; docs-keeper gets 20 minutes (#107) ([f5ea7cc](https://github.com/casper-assistant-ai/alerty-pl/commit/f5ea7cc))

### chore

- **process:** ledger, step-limit rule and log-reading item (#99) ([f185f5d](https://github.com/casper-assistant-ai/alerty-pl/commit/f185f5d))

## 1.23.1 (2026-11-24)

### fix

- **rcb:** skip gov.pl's home page served for an alert, so the live service stops re-sending its end ([a8d9532](https://github.com/casper-assistant-ai/alerty-pl/commit/a8d9532))

## 1.23.0 (2026-11-24)

### feat

- **agents:** the process-doctor looks again every 4 h while its issues stay open ([80e7bfe](https://github.com/casper-assistant-ai/alerty-pl/commit/80e7bfe))

### fix

- **site-check:** no second site-fixer while one still runs (#98) ([bfbac04](https://github.com/casper-assistant-ai/alerty-pl/commit/bfbac04))

## 1.22.1 (2026-11-24)

### fix

- **agents:** issues really close, and the process-doctor reads failed runs' logs ([364a1a9](https://github.com/casper-assistant-ai/alerty-pl/commit/364a1a9))
- **map:** take the FIRMS fires from GIBS WMTS and say when a tile fails (#94) ([e551d88](https://github.com/casper-assistant-ai/alerty-pl/commit/e551d88))

## 1.22.0 (2026-11-24)

### feat

- **agents:** process-doctor fixes the agents' process from their failures ([4c44f92](https://github.com/casper-assistant-ai/alerty-pl/commit/4c44f92))

## 1.21.3 (2026-11-24)

### fix

- **agents:** agent-health retires gh-aw's old failure issues and the Detection Runs tracker ([6816fb1](https://github.com/casper-assistant-ai/alerty-pl/commit/6816fb1))

## 1.21.2 (2026-11-24)

### fix

- **agents:** one self-closing health issue per failing agent instead of an issue per failure ([fccf91c](https://github.com/casper-assistant-ai/alerty-pl/commit/fccf91c))
- **process:** keep gh-aw's Detection Runs tracker out of the issue-worker queue (#91) ([ffbfd3c](https://github.com/casper-assistant-ai/alerty-pl/commit/ffbfd3c))

### chore

- **process:** retro 2026-11-24, dev share 64% (#93) ([80f85f6](https://github.com/casper-assistant-ai/alerty-pl/commit/80f85f6))

## 1.21.1 (2026-11-24)

### fix

- **agents:** fall back to glm-5.3/glm-5.1 and let Claude Code retry when z.ai answers 529 ([acb72e9](https://github.com/casper-assistant-ai/alerty-pl/commit/acb72e9))

## 1.21.0 (2026-11-23)

### feat

- **history:** accept a period ?od=&do= and carry it from the map's links (#71) ([2d47c05](https://github.com/casper-assistant-ai/alerty-pl/commit/2d47c05))

### fix

- **site:** count the live service apart from tile servers in the site check (#72) ([305c1cd](https://github.com/casper-assistant-ai/alerty-pl/commit/305c1cd))
- **server:** allow CORS from alerty.klioba.com and link the site there ([19de32a](https://github.com/casper-assistant-ai/alerty-pl/commit/19de32a))
- **process:** take dev-tasks at once instead of after 12 hours ([456a65d](https://github.com/casper-assistant-ai/alerty-pl/commit/456a65d))

## 1.20.2 (2026-11-23)

### fix

- **site:** keep the regex escapes of the site check's page checks (#67) ([b980f41](https://github.com/casper-assistant-ai/alerty-pl/commit/b980f41))

## 1.20.1 (2026-11-23)

### fix

- **ci:** quote the node test step name so ci.yml is valid YAML again ([025b3be](https://github.com/casper-assistant-ai/alerty-pl/commit/025b3be))
- **daily-status:** let the Claude engine run its shell tools with arguments ([3222448](https://github.com/casper-assistant-ai/alerty-pl/commit/3222448))

### chore

- **agents:** give the three watchers 20 minutes on GLM-5.4 ([aeacd71](https://github.com/casper-assistant-ai/alerty-pl/commit/aeacd71))
- **agents:** move ci-doctor, daily-status and issue-triage from Copilot to GLM-5.4 ([f236fb9](https://github.com/casper-assistant-ai/alerty-pl/commit/f236fb9))

## 1.20.0 (2026-11-23)

### feat

- **map:** links to a place and an Esri image, side-by-side image comparison ([108286f](https://github.com/casper-assistant-ai/alerty-pl/commit/108286f))

## 1.19.0 (2026-11-23)

### feat

- **process:** give-up ladder for issues the agents cannot solve ([6c95b7b](https://github.com/casper-assistant-ai/alerty-pl/commit/6c95b7b))

## 1.18.2 (2026-11-23)

### fix

- **map:** ignore impossible dates in the period URL and test the period logic ([e98fe93](https://github.com/casper-assistant-ai/alerty-pl/commit/e98fe93))

### test

- **parser:** pin the status clock, update splitting, list edges and what update() keeps ([82aa7b4](https://github.com/casper-assistant-ai/alerty-pl/commit/82aa7b4))
- **changelog:** cover the LEGACY hand-mapping of prose commits (#59) ([4890bda](https://github.com/casper-assistant-ai/alerty-pl/commit/4890bda))

### ci

- run every node test file in its own step ([eab8920](https://github.com/casper-assistant-ai/alerty-pl/commit/eab8920))
- **security:** security-fixer agent closes Security and quality alerts ([57c284e](https://github.com/casper-assistant-ai/alerty-pl/commit/57c284e))
- make the Dependabot config valid and map its web-editor commit ([845fd66](https://github.com/casper-assistant-ai/alerty-pl/commit/845fd66))
- weekly Dependabot checks ([8253358](https://github.com/casper-assistant-ai/alerty-pl/commit/8253358))

### chore

- **agents:** move the z.ai agents from GLM-5.3 to GLM-5.4 ([a9cc367](https://github.com/casper-assistant-ai/alerty-pl/commit/a9cc367))
- no AI co-author lines in commits; SHA references after the history rewrite ([d164ea9](https://github.com/casper-assistant-ai/alerty-pl/commit/d164ea9))

## 1.18.1 (2026-11-23)

### fix

- **history:** stop the sticky month heading covering row links on touch (#54) ([0b220b9](https://github.com/casper-assistant-ai/alerty-pl/commit/0b220b9))

## 1.18.0 (2026-11-23)

### feat

- **site:** show the hour and minute of every release and change (#50) ([ef1dae9](https://github.com/casper-assistant-ai/alerty-pl/commit/ef1dae9))

### test

- **parser:** a failing page keeps the old archive entries (#51) ([4a42234](https://github.com/casper-assistant-ai/alerty-pl/commit/4a42234))

### chore

- **process:** retro 2026-11-23, dev share 69% (#53) ([9ff948d](https://github.com/casper-assistant-ai/alerty-pl/commit/9ff948d))

## 1.17.6 (2026-11-23)

### fix

- **map:** retry vendored Leaflet once when its first load is dropped (#47) ([21ebef8](https://github.com/casper-assistant-ai/alerty-pl/commit/21ebef8))

## 1.17.5 (2026-11-23)

### fix

- **mobile:** the tab menu scrolls only sideways, not up and down ([b5dde9b](https://github.com/casper-assistant-ai/alerty-pl/commit/b5dde9b))

## 1.17.4 (2026-11-23)

### fix

- **mobile-audit:** stop the click round when a button leaves the page ([9b1468f](https://github.com/casper-assistant-ai/alerty-pl/commit/9b1468f))

## 1.17.3 (2026-11-23)

### fix

- **mobile:** phone audit fixes and a mobile audit in the site check ([d90ad86](https://github.com/casper-assistant-ai/alerty-pl/commit/d90ad86))

## 1.17.2 (2026-11-22)

### fix

- **shelters:** say where to unblock location when the phone does not ask ([ec944f4](https://github.com/casper-assistant-ai/alerty-pl/commit/ec944f4))

### test

- **parser:** cover the chemical and other categories (#33) ([f778424](https://github.com/casper-assistant-ai/alerty-pl/commit/f778424))

### ci

- catch broken HTML and raw markup on the live site ([849df9c](https://github.com/casper-assistant-ai/alerty-pl/commit/849df9c))

## 1.17.1 (2026-11-22)

### fix

- **map:** incursions start where they were launched; Ukraine only as transit ([7cde305](https://github.com/casper-assistant-ai/alerty-pl/commit/7cde305))

## 1.17.0 (2026-11-22)

### feat

- **map:** animate missile and drone incursions into Poland; red days on the slider ([b23b571](https://github.com/casper-assistant-ai/alerty-pl/commit/b23b571))

## 1.16.0 (2026-11-22)

### feat

- **shelters:** map of shelter points with the nearest ones and navigation ([8ebd096](https://github.com/casper-assistant-ai/alerty-pl/commit/8ebd096))

## 1.15.0 (2026-11-22)

### feat

- **map:** pick a period instead of a day; Wayback follows its end ([5e29b44](https://github.com/casper-assistant-ai/alerty-pl/commit/5e29b44))
- **map:** filter the map to one category from the legend (#29) ([0db5659](https://github.com/casper-assistant-ai/alerty-pl/commit/0db5659))

### fix

- **live:** name test alerts' area as a trial ([cbc6c15](https://github.com/casper-assistant-ai/alerty-pl/commit/cbc6c15))

### docs

- complete the team roster and the geo data notes (#27) ([fe73822](https://github.com/casper-assistant-ai/alerty-pl/commit/fe73822))
- **agents:** three learned rules from the first week of agent runs (#28) ([414d6a8](https://github.com/casper-assistant-ai/alerty-pl/commit/414d6a8))

## 1.14.0 (2026-11-22)

### feat

- **live:** alerts within seconds, with Telegram, e-mail and Web Push ([251b5ee](https://github.com/casper-assistant-ai/alerty-pl/commit/251b5ee))

### fix

- **live:** load common.js outside a browser too ([bbaedad](https://github.com/casper-assistant-ai/alerty-pl/commit/bbaedad))

### ci

- start the live service in CI; update data every 30 min ([7aac9cd](https://github.com/casper-assistant-ai/alerty-pl/commit/7aac9cd))

## 1.13.1 (2026-11-22)

### fix

- **agents:** the PR gate sends a conflicting PR to the fixer ([db24990](https://github.com/casper-assistant-ai/alerty-pl/commit/db24990))
- **agents:** the PR reviewer rejects behaviour-free churn even when an issue asks for it ([a0c09ae](https://github.com/casper-assistant-ai/alerty-pl/commit/a0c09ae))
- **agents:** the PR gate waits for the reviewer and fixer it starts ([b617566](https://github.com/casper-assistant-ai/alerty-pl/commit/b617566))

### test

- **site:** cover the common.js date and category helpers with node (#22) ([3e6de5b](https://github.com/casper-assistant-ai/alerty-pl/commit/3e6de5b))

### chore

- **process:** retro 2026-11-22, dev share 70% (#26) ([57589b7](https://github.com/casper-assistant-ai/alerty-pl/commit/57589b7))

## 1.13.0 (2026-11-22)

### feat

- **agents:** PR fixer repairs agent PRs in their own branch before the gate gives up ([7106619](https://github.com/casper-assistant-ai/alerty-pl/commit/7106619))

## 1.12.0 (2026-11-22)

### feat

- **site:** show powiat and gmina names for each alert ([4674c53](https://github.com/casper-assistant-ai/alerty-pl/commit/4674c53))

## 1.11.0 (2026-11-22)

### feat

- **agents:** PR reviewer agent; gate merges or closes every agent PR itself ([4a7ffeb](https://github.com/casper-assistant-ai/alerty-pl/commit/4a7ffeb))

### test

- **parser:** cover nationwide drill, fire alert and multi-update alerts (#18) ([19b10dd](https://github.com/casper-assistant-ai/alerty-pl/commit/19b10dd))

## 1.10.2 (2026-11-22)

### fix

- **agents:** CI doctor reads job logs of pull request runs ([377c6a0](https://github.com/casper-assistant-ai/alerty-pl/commit/377c6a0))

## 1.10.1 (2026-11-22)

### fix

- **agents:** let workflows started by github-actions[bot] activate the agents ([ff94c01](https://github.com/casper-assistant-ai/alerty-pl/commit/ff94c01))

## 1.10.0 (2026-11-22)

### feat

- **site:** cross-link analytics rankings to history with a powiat filter (#15) ([41acfba](https://github.com/casper-assistant-ai/alerty-pl/commit/41acfba))

### fix

- **agents:** count the worker's daily improvement by a visible first line ([4c5c008](https://github.com/casper-assistant-ai/alerty-pl/commit/4c5c008))
- **agents:** gate closes the issues a merged agent PR fixes; audit timeout 40 min ([87772c5](https://github.com/casper-assistant-ai/alerty-pl/commit/87772c5))

### test

- **changelog:** cover lint subjects and the next version number (#16) ([fe3251e](https://github.com/casper-assistant-ai/alerty-pl/commit/fe3251e))
- **parser:** cover status TTL, drill windows and weather/ordnance/drill alerts (#13) ([31b79ac](https://github.com/casper-assistant-ai/alerty-pl/commit/31b79ac))

### ci

- **gate:** approve the waiting CI runs of agent PRs ([bd29b9a](https://github.com/casper-assistant-ai/alerty-pl/commit/bd29b9a))

### chore

- **process:** needs a maintainer - raise security-auditor timeout to 40 (#14) ([b873a13](https://github.com/casper-assistant-ai/alerty-pl/commit/b873a13))

## 1.9.0 (2026-11-22)

### feat

- **agents:** issue-worker takes every issue to a PR or a reasoned close ([e445301](https://github.com/casper-assistant-ai/alerty-pl/commit/e445301))
- **process:** run process-retro daily over a rolling 7-day window ([dae062f](https://github.com/casper-assistant-ai/alerty-pl/commit/dae062f))

### chore

- **process:** retro 2026-11-21, dev share 60% (#12) ([51b1cc9](https://github.com/casper-assistant-ai/alerty-pl/commit/51b1cc9))

## 1.8.1 (2026-11-21)

### fix

- **process:** count agent-coach and process-retro as process agents, not builders ([4dffb32](https://github.com/casper-assistant-ai/alerty-pl/commit/4dffb32))

### chore

- **process:** retro 2026-11-21, dev share 60% (#11) ([5615b11](https://github.com/casper-assistant-ai/alerty-pl/commit/5615b11))

## 1.8.0 (2026-11-21)

### feat

- **process:** weekly process-retro agent that keeps the team developing ([e2139c1](https://github.com/casper-assistant-ai/alerty-pl/commit/e2139c1))

## 1.7.0 (2026-11-21)

### feat

- **map:** day slider, Esri Wayback and NASA imagery, NASA FIRMS fires ([1f885b6](https://github.com/casper-assistant-ai/alerty-pl/commit/1f885b6))

## 1.6.0 (2026-11-21)

### feat

- **site-check:** hourly headless check of the live site and a site-fixer agent ([95da703](https://github.com/casper-assistant-ai/alerty-pl/commit/95da703))
- **changelog:** Zmiany page with semver releases built from Conventional Commits ([eb060fc](https://github.com/casper-assistant-ai/alerty-pl/commit/eb060fc))

## 1.5.1 (2026-11-21)

### fix

- **regions:** re-parse cached alerts after the Warsaw-area town rules (#7) ([e9f75cb](https://github.com/casper-assistant-ai/alerty-pl/commit/e9f75cb))

## 1.5.0 (2026-11-21)

### feat

- alert history since 2021, analytics page and a redesign ([040db28](https://github.com/casper-assistant-ai/alerty-pl/commit/040db28))

## 1.4.0 (2026-11-21)

### feat

- **site:** honest status signals, reduced-motion opt-in, live-region alarm announcements (#5) ([1fdd28c](https://github.com/casper-assistant-ai/alerty-pl/commit/1fdd28c))

## 1.3.0 (2026-11-21)

### feat

- **regions:** map Warsaw-area towns to powiaty (#4) ([6313095](https://github.com/casper-assistant-ai/alerty-pl/commit/6313095))

## 1.2.0 (2026-11-21)

### feat

- **agents:** developer agents on z.ai (GLM-5.3) with the site-designer, security-auditor and agent-coach skills ([eb8df96](https://github.com/casper-assistant-ai/alerty-pl/commit/eb8df96))

## 1.1.1 (2026-11-21)

### fix

- **deploy:** retry the Pages deploy when the artifact is not listed yet ([1d7350e](https://github.com/casper-assistant-ai/alerty-pl/commit/1d7350e))

## 1.1.0 (2026-11-21)

### feat

- **monitoring:** agent monitoring with gh-cao, alert times in the history fixed ([ef40b0f](https://github.com/casper-assistant-ai/alerty-pl/commit/ef40b0f))

## 1.0.1 (2026-11-21)

### fix

- **update:** autostash meta.json before the rebase ([c2871d9](https://github.com/casper-assistant-ai/alerty-pl/commit/c2871d9))

## 1.0.0 (2026-11-21)

### feat

- alert map of Poland from gov.pl RCB, run by an agent team ([0b213ac](https://github.com/casper-assistant-ai/alerty-pl/commit/0b213ac))
