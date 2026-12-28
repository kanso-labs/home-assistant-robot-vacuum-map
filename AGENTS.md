# AGENTS.md

Guidance for coding agents working in this repository.

## What this is

A Home Assistant custom integration, installed through HACS, that draws a live
map of a robot vacuum from Xiaomi's cloud. Its domain is `robot_vacuum_map`.

It is built on Bartek Igielski's
[Better Xiaomi Cloud Map Extractor](https://github.com/Igloczek/better-xiaomi-cloud-map-extractor),
a hard fork of Piotr Machowski's
[Xiaomi Cloud Map Extractor](https://github.com/PiotrMachowski/Home-Assistant-custom-components-Xiaomi-Cloud-Map-Extractor),
and made kanso-labs' own so that the Xiaomi Robot Vacuum S20+
(`xiaomi.vacuum.b108gl`) is drawn live. Its integration is Better's, renamed,
with the differences [`FORK.md`](./FORK.md) lists. `main` begins at Piotr
Machowski's v3.0.0-alpha-24, `688fe3e` on its `dev_extracted_libraries` branch,
the commit Better starts from too, with that history below it; see Upstream.

| Path                                            | What it is                                                                 |
| ----------------------------------------------- | -------------------------------------------------------------------------- |
| `custom_components/robot_vacuum_map/`           | The integration: config and options flows, coordinator, entities           |
| `custom_components/robot_vacuum_map/connector/` | Better's cloud connector, and one vacuum class per map API                 |
| `custom_components/robot_vacuum_map/brand/`     | The icon and logo, which Home Assistant 2026.3 and later serves from here  |
| `tests/`                                        | pytest, through Home Assistant's own `pytest-homeassistant`                |
| `blueprints/`                                   | Piotr Machowski's automations, written for v2's YAML camera, not re-tested |
| `images/`                                       | What `README.md` shows                                                     |

The blueprints stay because users import them by URL, but nothing here links
them, and they drive the camera the way v2 did rather than through v3's **Update
map** switch.

## Commands

Everything runs from the repository root, after `mise install` has put the
Python and uv that `.tool-versions` pins on the path.

| Task                           | Command                                                                                                                        | Notes                                                           |
| ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------- |
| Install the tools              | `mise install`                                                                                                                 |                                                                 |
| Run the tests                  | `uv run pytest`                                                                                                                | Against the Home Assistant release `pyproject.toml` pins        |
| Lint Python                    | `uv run ruff check`                                                                                                            | `Lint Python` runs this in CI                                   |
| Format YAML, JSON and Markdown | `npx prettier --write .`                                                                                                       | CI checks at the version `lint.yaml` pins in `PRETTIER_VERSION` |
| Validate with hassfest         | `docker run --rm -v "$PWD:/github/workspace" "$(grep -o 'ghcr.io/home-assistant/hassfest:[^ ]*' .github/workflows/lint.yaml)"` | The image and tag `lint.yaml` runs, read from it                |

HACS validation runs only in CI, as `Validate with HACS`. It reads the
repository through the GitHub API at the pushed ref, so there is nothing for it
to check before a push.

The `Test` workflow measures coverage with `pytest-cov` and uploads it to GitHub
as `code-coverage/pytest`, so a ruleset can gate on it. `fail-on-error` is off
on the upload, so an outage there cannot hold up a merge behind green tests.
`uv run pytest` alone measures nothing; add
`--cov=custom_components/robot_vacuum_map` to see the table.

There is no root `package.json`, so there is no `format` script. Prettier runs
through `npx`, as in `home-assistant-applications`.

## Conventions

### Shared with the other `kanso-labs` repositories

The canonical text is
[`CONVENTIONS.md`](https://github.com/kanso-labs/.github/blob/main/CONVENTIONS.md)
in `kanso-labs/.github`; this is a copy, kept in step by hand. Change that file
first, then every copy.

- **Keys in JSON and YAML are ordered by name.** Files whose order carries
  meaning are exempt: workflows, where step order is execution order;
  changelogs, which are chronological; and `package.json`, where the npm
  ecosystem expects `name` and `version` first.
- **A workflow's filename is the kebab-case of its `name:` field.** Reusable
  workflows, meaning those triggered only by `workflow_call`, take a leading
  underscore.
- **Job names and step names are imperative verb phrases.** Job ids, step ids,
  and matrix keys are exempt.
- **Actions are pinned to exact release tags**, `actions/checkout@v7.0.1`, never
  `@main` and never a tag the publisher moves — `@v7` and `@v7.0` both move.
  Renovate opens the bump pull requests, and it has nothing to open when the pin
  never changes: `frenck/action-app-linter@v2.21` sat still through a repository
  rename and a release that fixed something a consumer was working around,
  because the tag it named was moved onto both.
- **Dependency versions are pinned exactly.** Every `dependencies`,
  `devDependencies`, and `optionalDependencies` entry is a bare version,
  `1.2.3`, never `^1.2.3`, `~1.2.3`, `>=1.2.3`, `*`, `1.x`, or an `||` union.
  Renovate opens those bumps too. `peerDependencies` are the deliberate
  exception: they state what the consumer's own installed copy must satisfy, so
  ranges are correct there and stay.
- **`.tool-versions` pins a fully-specified version on every line**,
  `nodejs <major>.<minor>.<patch>`, never `nodejs 24` or `nodejs lts`.

### Where this repository departs from them

- **`manifest.json` keeps `domain` and `name` first**, because hassfest requires
  it, as `package.json` keeps `name` and `version` first. The other keys are
  ordered by name.
- **The blueprints keep Piotr Machowski's order**, because it carries meaning
  there: Home Assistant shows a blueprint's inputs in the order they are
  written, and each of its `variables` can read only those above it.
  `icons.json` and `translations/en.json` carry none, since Home Assistant looks
  every string up by key, so they are ordered by name.
- **A requirement Home Assistant already pins is not pinned in
  `manifest.json`.** Home Assistant installs an integration's requirements under
  its own package constraints, so a second pin would conflict with Home
  Assistant's the first time either moved, and hassfest 2026.10 rejects one.
  Pillow, which Home Assistant itself depends on, is left out altogether.
  `python-miio` and `vacuum-map-parser-roborock`, which its `xiaomi_miio` and
  `roborock` integrations pin, take that pin as a minimum, `>=`. Every other
  requirement is pinned exactly.

**ruff lints the Python, and Prettier formats the YAML, JSON and Markdown.**
ruff takes Better Xiaomi Cloud Map Extractor's settings: line length 120 and
Home Assistant Core's correctness, async, logging and security rules, with no
waivers. Nothing formats the Python, because Better does not: reformatting its
files would make every later sync from it conflict. Write new Python in the
style of the file around it. `pyproject.toml` pins every development dependency
exactly, and its `version` of `0.0.0` is only there because uv needs one: the
integration's version is `manifest.json`'s.

## Releases

HACS installs an integration from its GitHub releases. It offers the five latest
and installs the newest, so nothing reaches an installed instance until a
release is cut.

release-please cuts them, through the shared workflow in
[`kanso-labs/actions`](https://github.com/kanso-labs/actions), which
`.github/workflows/release-please.yaml` calls at a pinned tag, as the siblings
do. A push to `main` keeps the release pull request current, the daily 12:15 UTC
run is the only one that merges it, and `workflow_dispatch` re-proposes a stuck
one.

- **One package, at the root**, tagged `v<version>`. `manifest.json`'s `version`
  is written through `extra-files`. Never edit it by hand.
- **`feat` and `fix` release, and nothing else does.** Below 1.0.0, `feat` takes
  a minor and `fix` a patch. Every other type, `deps` included, sits in a hidden
  changelog section, and a run whose commits are all hidden opens no release
  pull request.
- **`deps` is hidden here, unlike in the siblings.** Every commit belongs to the
  one root package, so a visible `deps` would make each Renovate bump to an
  action or a formatter cut a release that HACS then offers as an update
  changing nothing. The bumps that do change an installed integration, to
  `manifest.json`'s requirements, are typed `fix` by `.github/renovate.json`.
- **`bootstrap-sha` is `688fe3e`**, Piotr Machowski's last commit before this
  repository's, so no changelog lists his history.
- **`initial-version` is `0.1.0`.** `bump-minor-pre-major` only governs bumps
  from an earlier release. With no release yet, release-please would have
  started at 1.0.0.

### Renovate

The organization's runner in
[`kanso-labs/renovate`](https://github.com/kanso-labs/renovate) manages this
repository, and `.github/renovate.json` shapes what it opens:

- **`manifest.json`'s requirements** are read by Renovate's own
  `homeassistant-manifest` manager. They are typed `fix`, and each lands in one
  pull request with its `pyproject.toml` twin, because Renovate names the branch
  after the package.
- **The hassfest image, `homeassistant` and `pytest-homeassistant`** move
  together, in one "Home Assistant" pull request. The hassfest image also
  carries every Home Assistant beta, as `2026.10.0b7`, and Renovate's docker
  versioning reads the `b7` as a prerelease, so it never offers one while the
  current tag is a release.
- **PyTurboJPEG, protobuf, `python-miio` and `vacuum-map-parser-roborock` are
  never bumped.** They are pinned to what Home Assistant itself pins, and move
  by hand with the Home Assistant bump that changes those pins. For the last two
  that is the manifest's minimum as well: one above Home Assistant's pin could
  not be installed.
- **`.tool-versions`** is read by Renovate's `asdf` manager. Its `mise` manager
  reads only `mise.toml` files.
- **Python takes patches but never a new minor.** Home Assistant runs the
  integration on its own Python, 3.14 alone as of 2026.11, so the tests stay on
  that line. The next minor moves by hand with the Home Assistant release that
  adopts it, together with `requires-python` and ruff's `target-version`. The
  rule matches `matchDepNames`, not `matchPackageNames`: the `asdf` manager
  looks Python up as the GitHub tags of `python/cpython`, which is its package
  name, so a rule on the package name `python` matched nothing and let 3.15.0 in
  through #124.

`@renovate rebase` on one of its pull requests works through
`.github/workflows/renovate-command.yaml`, which calls the shared
`_renovate-command.yaml`.

### Dependabot

Dependabot opens security fixes only; no version updates are configured for it.
Its pull requests merge themselves, as Renovate's minor and patch ones do,
through `.github/workflows/dependabot-auto-merge.yaml`, which calls the shared
`_dependabot-auto-merge.yaml` in `kanso-labs/actions` at a pinned tag. The
shared workflow enables squash auto-merge for minor and patch updates and leaves
majors for a person. Only `main`'s copy of the caller runs for a Dependabot pull
request, so a change to it cannot be tried from a branch.

`.github/dependabot.yaml` keeps Dependabot to security updates alone, with
`open-pull-requests-limit: 0` on each entry, and sets the title prefix. A fix to
a runtime dependency in the `uv` entry is typed `fix`, not `deps`: `deps` is
hidden in this repository's changelog, so a security fix typed `deps` would
never release, and HACS would offer installed instances nothing. Dependabot
types a development-only dependency with `prefix-development`, set to `deps`,
which releases nothing. `github-actions` takes `deps`. Dependabot's security
updates can fail to resolve against the pins this repository holds to match Home
Assistant (a pillow fix is one, `dependency_file_not_resolvable`); nothing here
ignores them, and the pins move by hand with the Home Assistant bump.

## Upstream

Upstream is
[Better Xiaomi Cloud Map Extractor](https://github.com/Igloczek/better-xiaomi-cloud-map-extractor),
on its `master` branch, which the `better` remote names. The integration was
rebased on Better 1.0.20, `57e7ed8`, after 0.13.8, and changes come in from it
by cherry-pick. [`FORK.md`](./FORK.md) is the reference for both: the
differences from Better that are deliberate, the last Better commit synced, and
the procedure, step by step.

**Keep Better's files as Better has them.** A sync stays a cherry-pick only
while they differ from Better's by the rename alone, and by the differences
`FORK.md` lists. Put a change of this repository's own in a module of its own
where Better's code has a hook for it, as `vacuum_xiaomi_extended.py` does, and
add any edit to a Better file to `FORK.md`'s table in the same pull request.

Piotr Machowski's
[Xiaomi Cloud Map Extractor](https://github.com/PiotrMachowski/Home-Assistant-custom-components-Xiaomi-Cloud-Map-Extractor)
reaches this repository through Better. A change Better has not taken is ported
by hand, from its `dev_extracted_libraries` branch or from
`refs/pull/<number>/head` for an open pull request, with a test that fails
without it. None of its tags came across: this repository's first tag is its own
`v0.1.0`.

Credit the author of anything ported, from either, with a `Co-authored-by:`
trailer. The squash merge keeps only the pull request title, so make sure the
trailer is still in the merge box when the pull request merges.

What this repository proves on hardware goes back to Better as a pull request,
or to Piotr Machowski's repository as a comment on the pull request it came
from, and only on the account owner's go-ahead, since either is public.

## Commits and pull requests

Pull requests are squash-merged, with the pull request title as the commit
subject and an empty body. That title becomes the only commit on `main` and the
only thing release-please reads, so it is a Conventional Commit:

| Type of the pull request title | Effect               |
| ------------------------------ | -------------------- |
| `feat`                         | releases, minor bump |
| `fix`                          | releases, patch bump |
| anything else                  | no release           |

A `!` marks a breaking change, which also takes a minor below 1.0.0.

Work lands as stacked pull requests, each based on the one below it. `Lint` and
`Test` run on every pull request for that reason, not only on those into `main`,
and the `Default` ruleset requires `Lint` and `Test` before anything merges into
`main`.

Write branch commits conventionally anyway. They are what a reviewer reads while
the pull request is open, even though only the title survives the merge.

## Traps

**HACS's `brands` check is ignored, and `brand/icon.png` is checked in its
place.** HACS 2.0.5, its newest release, looks for brand images only in
home-assistant/brands, where `robot_vacuum_map` will never be listed. The check
that also reads an integration's own `brand/` directory,
[hacs/integration#5128](https://github.com/hacs/integration/pull/5128), is on
HACS's main branch but in no release. So `lint.yaml` passes
`INPUT_IGNORE: brands` and tests for the icon itself, and `tests/test_brand.py`
checks every image. Remove the ignore at the first HACS release that carries the
local check.

**`LICENSE.md` is not the organization's byte-identical copy.** MIT requires
keeping the copyright notices of the work this copies, so this one carries Piotr
Machowski's line and Bartek Igielski's, for Better, above Kanso Labs'. Better's
own licence carries Piotr Machowski's line alone; Bartek Igielski's is this
repository's credit for Better's code. Neither formatter touches the file, as
with every other copy.

**Prettier formats `manifest.json` with its `json-stringify` parser.**
release-please rewrites the file with `JSON.stringify`, which puts every array
on its own lines, while Prettier's `json` parser collapses short ones. Without
the override in `.prettierrc`, every release pull request would fail
`Check formatting`.

**Home Assistant's test harness installs no requirements**, the integration's or
its own components'. `pyproject.toml`'s test group therefore repeats
`manifest.json`'s pins, taking Home Assistant's pin where the manifest names a
minimum, and adds PyTurboJPEG, which Home Assistant's camera requires, and
protobuf. A requirement bumped in one file and not the other leaves the tests
running something no install does.

**`vacuum-map-parser-ijai` imports protobuf without declaring it.** The
connector imports every map API at start-up, so an install without protobuf
cannot load the integration at all. Home Assistant's container image carries it,
because its `requirements_all.txt` pulls it in, but a bare Home Assistant Core
install may not.

**The tests use `pytest-homeassistant`, not
`pytest-homeassistant-custom-component`.** The second, a community package,
stopped at Home Assistant 2026.10.4 when Home Assistant began publishing its own
harness from `packages/pytest-homeassistant` in its core repository, and its
README now calls itself broken. The new one is versioned as the Home Assistant
release it pins, so Renovate's PEP 440 versioning reads a beta, `2026.11.0b4`,
as one and does not offer it. Its `hass` fixture enables custom integrations by
itself, and it wants respx's pytest plugin off, which `addopts` in
`pyproject.toml` does. The two cannot be installed together.

**Once a release exists, HACS validates the latest release as well as the ref.**
The first release pull request was merged seconds before its tag was readable,
and failed `Validate with HACS` with
`Repository structure for v0.1.0 is not compliant`. The same check passed on
`main` a minute later. Re-run it before looking for a structural problem.

**`Closes #N` in a pull request body has not linked the issue here.** None of
the first pull requests picked up its closing keyword, so merging them closed
nothing, and the issues were closed by hand. The siblings' pull requests link
normally, and the cause is not known. Check the issue after a merge.

**Xiaomi Home is read, never imported.** When Xiaomi's own integration,
`xiaomi_home`, has the vacuum, `xiaomi_home.py` reads the S20+'s status and live
properties from its entities, and the map's device names its device as its
`via_device_id`. Its license reserves its code and its cloud API for itself, so
this integration goes through Home Assistant's registries and states alone.
Since Home Assistant 2026.8 a device belongs to one config entry, so the two
cannot share a device.

**The minimum Home Assistant, 2026.9, is in `hacs.json` and `README.md`, and no
check holds it.** It is Better's minimum too. CI tests only the release
`pyproject.toml` pins, so an older one breaks unseen: the suite passes on
2026.9.0, eight tests fail on 2026.8.0, and on 2026.7.0 setup crashes beside
Xiaomi Home, because its device registry has no
`async_get_device_by_identifier`. When a sync brings a newer minimum from
Better, move both files.

**`except A | B` does not catch anything.** Python raises `TypeError` when it
matches an exception against a union; only a tuple works. ruff's `B030` reports
it, and the connector carried one until ruff arrived.

**CodeQL's RC4 alerts are dismissed, not fixed.**
`py/weak-cryptographic-algorithm` flags `encrypt_rc4` and `decrypt_rc4` in
`connector/xiaomi_cloud/utils.py`, but the cipher is Xiaomi's choice, not this
integration's. Every call to `api.io.mi.com` goes through
`execute_api_call_encrypted`, which names it in the
`MIOT-ENCRYPT-ALGORITHM: ENCRYPT-RC4` header, and the cloud answers in RC4 too.
Each request is keyed by the SHA-256 of the session's `ssecurity` and its own
nonce, and travels over HTTPS, so TLS is what keeps it private. Alerts #9 to #12
are dismissed as "Won't fix", with #94 as the reason. Excluding the rule instead
would take CodeQL's advanced setup, and would hide it across the whole
repository.

Moving or renaming `utils.py` raises the alerts again under new numbers. Both
renames did, and closed #1 to #8 as fixed although nothing had changed. The pull
request that moves the file passes CodeQL all the same, since a rename adds no
new code; the alerts appear once it merges. Dismiss them the same way.

The rebase on Better raised six more of the same kind, dismissed as "Won't fix"
as well. #15 and #16 are `py/weak-cryptographic-algorithm` on AES-ECB in
`vacuum_ijai.py`, which is how iJai vacuums encrypt their maps. #13 and #14 are
the same rule in `tests/ijai_map.py`, which builds synthetic iJai maps that way.
#17 and #18 are `py/weak-sensitive-data-hashing` in `tests/fake_xiaomi.py` and
`tests/log_secrets.py`, which hash a test password with MD5 as Xiaomi's login
does. A sync from Better that moves these files raises them again; dismiss them
the same way.

The sync with Better 1.7.0 raised two more, both in tests kept as Better has
them. #20 is `py/weak-sensitive-data-hashing` in `tests/test_config_flow.py`,
the same MD5 of a test password, dismissed as "Won't fix". #21 is
`py/incomplete-url-substring-sanitization` in `tests/test_command_region.py`,
dismissed as "Used in tests": the test only picks which recorded requests to
check, and its next assertion checks the whole host prefix.

A new alert in shipped code, or under a rule not named here, is a question for
the account owner and not a dismissal.
