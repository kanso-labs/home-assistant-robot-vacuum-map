# Plan: rebase Robot Vacuum Map onto Better Xiaomi Cloud Map Extractor

Status: carried out as the stack of pull requests in section 3. This is the
mapping that `FORK.md` is written from; the decisions are at the end.

- Ours: `kanso-labs/home-assistant-robot-vacuum-map` `main` at `d335bb8`
  (0.13.8).
- Better: `Igloczek/better-xiaomi-cloud-map-extractor` `master` at `57e7ed8`
  (1.0.20, MIT), fetched as the git remote `better`.
- **Common ancestor: `688fe3e`** (upstream v3.0.0-alpha-24). Better carries 145
  commits after it, we carry 211. Most of ours are Renovate and release commits;
  about 50 change behaviour or docs.
- Size of each side's change to the integration since `688fe3e`: Better
  +8559/−3349 across 85 files, ours +3443/−2046 across 57 files.

## 1. Better's "Active differences" against our code

Legend: **have** = we already do the same thing; **conflicts** = we do it
differently and must choose; **take** = we don't have it, take it as is (renamed
to our domain).

| Better row                                 | Verdict                           | Notes                                                                                                                                                                                                                                                                                                                                 |
| ------------------------------------------ | --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Project identity                           | **conflicts → keep ours**         | Their domain, name, icon, `issue_tracker`, codeowners and README voice are dropped. Ours stay: `robot_vacuum_map`, "Robot Vacuum Map", `@rodrigoscna`, our `brand/`, `integration_type: device`.                                                                                                                                      |
| Import from the original                   | **drop**                          | `migration.py`, `flow/original.py`, `original_yaml.py` and the import menu. See decision 3.                                                                                                                                                                                                                                           |
| Test suite                                 | **conflicts → keep our harness**  | Better runs on `pytest-homeassistant-custom-component` 0.13.375, which our AGENTS.md records as stopped at HA 2026.10.4. Their ~50 test files are taken and ported to `pytest-homeassistant` (fixture names, respx plugin off). Their `flow_results_render`/`issues_render` translation checks are worth keeping.                     |
| CI and lint                                | **conflicts → keep ours**         | Their `tests.yml`, `hacs.yaml`, `hassfest.yaml`, `release.yaml`, `scripts/verify` are dropped; our `lint.yaml`/`test.yaml`/release-please stay. Their ruff rule set (HA Core subset) is stricter than our defaults in places: adopt the rules, see decision 1 for formatting. Their `manifest.json` `requirements` rule matches ours. |
| Release packaging                          | **drop**                          | We ship through release-please and HACS without a zip (`hacs.json` has no `zip_release`). Their `release.yaml` and `filename` are not taken.                                                                                                                                                                                          |
| Device list timeout (`except A \| B`)      | **have**                          | Fixed by ruff `B030` here. Same result.                                                                                                                                                                                                                                                                                               |
| Re-authentication target                   | **have, theirs is broader**       | Our #184 fixed the host lookup; theirs adds `reauth_wrong_vacuum` and duplicate-by-`unique_id`. Take theirs.                                                                                                                                                                                                                          |
| Cloud session renewal (`passToken`)        | **have, take theirs**             | Our #187 did the same in our one-file `connector.py`. Better split the cloud code into `cloud_session.py`, `renewal.py`, `login_*.py`, `network.py`; ours is superseded. Check that the store format reads sessions our 0.13.x wrote (both add `pass_token`; verify key names).                                                       |
| Network errors never log in                | **take**                          |                                                                                                                                                                                                                                                                                                                                       |
| No secrets in the log or diagnostics       | **have, take theirs**             | Our #69 is a subset. Keep our `test_cloud_logging.py` assertions as extra proof if they still apply.                                                                                                                                                                                                                                  |
| Map API of YAML entries                    | **take**                          | Harmless; only matters with legacy YAML (decision 3).                                                                                                                                                                                                                                                                                 |
| Re-authentication explains why             | **take**                          |                                                                                                                                                                                                                                                                                                                                       |
| Xiaomi map key (`model[-16:]`)             | **take**                          | b108gl is 20 characters, so unchanged for it.                                                                                                                                                                                                                                                                                         |
| Xiaomi unencrypted maps                    | **take**                          |                                                                                                                                                                                                                                                                                                                                       |
| Update cycle                               | **conflicts**                     | Both moved miio/parsing off the loop (ours #95, #185) and set `mapping={}` (ours #49): theirs supersedes. Their unchanged-map / `map_signal` scheme overlaps our #96 (download b108gl map/path only when they change) and #38 (keep refreshing while cleaning). Take theirs as the engine, then re-check #96 on top (section 2).      |
| Run state through the cloud                | **take**                          | Viomi/Roidmi/Dreame only.                                                                                                                                                                                                                                                                                                             |
| Ijai maps                                  | **take**                          | Our Ijai is upstream's plus parser 0.1.2.                                                                                                                                                                                                                                                                                             |
| Xiaomi live data and map index             | **conflicts (largest)**           | Their `xiaomi_miot.py` has a b108gl layout (status 2/1, map 7/1, trajectory 7/2, position 7/4, signal 7/1, 6/10, 2/11, 2/12) and its own trajectory decoder. Ours is `xiaomi_miot_enrichment.py` + `vacuum_xiaomi.py`. Their model table and room-key rules are wider; our b108gl specifics go on top (section 2).                    |
| Wrong map format repair                    | **take**                          |                                                                                                                                                                                                                                                                                                                                       |
| Map format upgrade repair                  | **take**                          |                                                                                                                                                                                                                                                                                                                                       |
| Unknown stored map format                  | **take**                          |                                                                                                                                                                                                                                                                                                                                       |
| QR login                                   | **have, take theirs**             | Our #186 (sign-in link) is one part of it.                                                                                                                                                                                                                                                                                            |
| Repairs for persistent failures            | **take**                          | New `issues.py`/`repairs.py`. Its issue texts link `ISSUES_URL`: point it at our tracker.                                                                                                                                                                                                                                             |
| Ijai: map saving off                       | **take**                          |                                                                                                                                                                                                                                                                                                                                       |
| Dreame: encrypted map without a known IV   | **take**                          | `ISSUES_URL` → ours.                                                                                                                                                                                                                                                                                                                  |
| Dreame md1808 maps                         | **take**                          |                                                                                                                                                                                                                                                                                                                                       |
| Vacuum listed in several regions           | **take**                          |                                                                                                                                                                                                                                                                                                                                       |
| Leftover original YAML                     | **drop with import** (decision 3) | Only useful after an import from the original.                                                                                                                                                                                                                                                                                        |
| Actionable failures                        | **take**                          |                                                                                                                                                                                                                                                                                                                                       |
| Ijai: fit to the explored area             | **take**                          | Off by default, so no visible change for existing entries.                                                                                                                                                                                                                                                                            |
| No offline map script                      | **have**                          | We have no `scripts/` directory.                                                                                                                                                                                                                                                                                                      |
| Unreadable map is a parse failure          | **take**                          |                                                                                                                                                                                                                                                                                                                                       |
| Login dead-ends                            | **take**                          |                                                                                                                                                                                                                                                                                                                                       |
| Agent bug reporting and issue triage       | **drop**                          | `scripts/agent-report`, `.agents/skills/report-problem`, `.github/triage*`, `agent_report.yml`, `docs/report-a-problem.md`, `CONTRIBUTING.md` parts. Their diagnostics `health` block stays (it's in the integration).                                                                                                                |
| Home Assistant timezone (drop `tzlocal`)   | **take**                          | Our `connector.py` still imports `tzlocal`; theirs reads HA's timezone.                                                                                                                                                                                                                                                               |
| HA resource & quality hygiene              | **take**                          |                                                                                                                                                                                                                                                                                                                                       |
| Force map update button enabled by default | **take**                          | Changes a default users see (button appears). Worth a line in the PR body.                                                                                                                                                                                                                                                            |
| Faster unchanged map updates & timings     | **take**                          | Must keep our b108gl "draw once / download on change" proofs green on top.                                                                                                                                                                                                                                                            |
| Diagnostics health record                  | **take, merge with ours**         | Our #64 adds the b108gl raw properties and trajectory to diagnostics; fold that into their `health`/`context` block.                                                                                                                                                                                                                  |
| (installs chart workflow, ROADMAP, TRIAGE) | **drop**                          |                                                                                                                                                                                                                                                                                                                                       |
| `.agents/skills/sync-upstream`             | **adapt**                         | Their sync procedure and `fork-differences.md` checklist are the model for our own "sync from Better" section (section 4).                                                                                                                                                                                                            |

## 2. Our intentional differences against Better

From `git log 688fe3e..main` (Renovate, release and lock-file commits left out)
and `CHANGELOG.md`.

| Ours                                                                                                                                                         | Verdict                         | Notes                                                                                                                                                                                                                                            |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Domain/name renames (#24, #43, #79), brand icon (#29), README/AGENTS (#37, #67)                                                                              | **survives**                    | Applied as a rename of Better's tree. Unique ids and config keys are the same shape in both (`<device_id>_<domain>_<key>`), so existing entries keep their entities. Verify with a 0.13.8 entry fixture.                                         |
| Xiaomi Home link: `via_device` (#81), status/position from `xiaomi_home` (#83), robot moves between downloads (#98), lookup without deprecated API (#104)    | **re-apply**                    | Better has nothing like it. `xiaomi_home.py` and its tests port as is; the hooks in `coordinator.py`, `entity.py` and `connector/__init__.py` must be re-done against Better's coordinator (`always_update=False`, health recorder).             |
| b108gl position and restricted areas as published (#73), no-go/walls (#48), no-mop from 2-11 `fb_point` (#60), drawn once (#197)                             | **re-apply, check overlap**     | Better reads 7/4 and lists 2/11, 2/12 only as a map signal; it relies on the parser drawing `fb_point`/`fb_walls` from the map JSON. Run our `tests/fixtures/b108gl` captures against Better first: keep only what Better does not already draw. |
| b108gl live robot 7-4 (#40), cleaning path (#46), trajectory decode                                                                                          | **likely superseded, prove it** | Better reads 7/4 and 7/2 and decodes the trajectory "confirmed on the S20+". Keep ours only where the fixtures show a difference (point format, mop runs, docked case).                                                                          |
| Keep refreshing while cleaning (#38), map/path only when they change (#96)                                                                                   | **mostly superseded**           | Better's update cycle + map signal + raw-bytes cache cover it. Re-check with our coordinator tests; re-apply the trajectory-object skip if theirs still downloads the path every update.                                                         |
| Docked orientation from the dock (#86)                                                                                                                       | **re-apply**                    | Not in Better.                                                                                                                                                                                                                                   |
| Default map name when the property has none (#58)                                                                                                            | **superseded**                  | Better has the "never named a map" and "last reported map" rules.                                                                                                                                                                                |
| 7C (qv41cn) unreachable areas (#178, external contributor)                                                                                                   | **re-apply**                    | Not in Better. Keep the `Co-authored-by` credit.                                                                                                                                                                                                 |
| b108gl diagnostics raw properties (#64)                                                                                                                      | **re-apply into `health`**      |                                                                                                                                                                                                                                                  |
| Default scale 4x for new entries (#76) and existing entries keeping their stored scale                                                                       | **re-apply**                    | Better's flow uses upstream's default. Small change in `flow/vacuum.py` + const.                                                                                                                                                                 |
| Session secrets out of the log (#69), passToken renewal (#187), QR link (#186), reauth host (#184), off-loop parsing (#95, #185), miio mapping warning (#49) | **superseded**                  | Better's versions are broader (section 1). Our tests for them are dropped where theirs cover the same case, kept where they add a case.                                                                                                          |
| `except A \| B` fix (ruff B030)                                                                                                                              | **superseded**                  |                                                                                                                                                                                                                                                  |
| CodeQL RC4 dismissal (#101)                                                                                                                                  | **survives, re-dismiss**        | `utils.py` moves/changes, so alerts #9–#12 reappear under new numbers after merge (AGENTS.md trap). Dismiss again.                                                                                                                               |
| Kanso tooling: release-please, Renovate, Dependabot, mise/uv, lint/test workflows, exact pins, `pytest-homeassistant`                                        | **survives**                    | Better's `requirements_test.txt`, `.python-version` and workflows are not taken.                                                                                                                                                                 |
| Manifest pins (`pybase64==`, `pycryptodome==`, `python-miio>=`)                                                                                              | **survives**                    | Better leaves them unpinned; we keep ours. Better also lists `protobuf`; we keep relying on HA (AGENTS.md trap) decision 5.                                                                                                                      |
| Changelog history                                                                                                                                            | **survives**                    | Not rewritten. The release that lands this gets a normal release-please entry.                                                                                                                                                                   |
| `blueprints/`                                                                                                                                                | **survives**                    | Same files on both sides.                                                                                                                                                                                                                        |

## 3. Mechanics

**Chosen: re-apply our work on top of Better's tree, as a short stack of pull
requests on a branch from `main`.**

A real merge was tried in a throwaway worktree (`git merge better/master` with
directory-rename detection): 67 conflicts, 22 of them rename/rename (both sides
renamed the same directory to different names), 32 rename/delete or
modify/delete, and the rest add/add or content. Resolving that is the same work
as a port, and the merge parent would be lost anyway: `main` takes only squash
merges, so the second parent never reaches it.

Porting Better's 145 commits onto ours is the larger job (their diff is 2.5×
ours and restructures the cloud code into modules we don't have). Re-applying
our ~20 behavioural changes onto Better is smaller and leaves our tree identical
to Better's except for a known, listed set of differences, which is what makes
later syncs cheap.

The stack (each PR based on the one below, all merged the same day, before the
daily 12:15 UTC release-please run, so no release ships a half-done state):

1. `feat: rebase the integration on Better Xiaomi Cloud Map Extractor 1.0.20` —
   Better's `custom_components/` tree renamed to `robot_vacuum_map` with our
   manifest identity, our `brand/`, `ISSUES_URL` pointing at our tracker, the
   import from the original and the v2 YAML import removed, and Better's tests
   ported to `pytest-homeassistant`. Our own tests whose subject moves to a
   later pull request leave with it and come back there; a module that no longer
   exists cannot even be imported, so marking them `xfail` would not work. Large
   but mostly a copy; the review is the list of what was _not_ copied.
2. `feat: read the vacuum's status and position from Xiaomi Home` — re-apply
   #81, #83, #98, #104.
3. `fix(xiaomi): keep the b108gl's own drawing on top of Better` — #73, #48,
   #60, #197, #86, #64, #178, and whatever of #40/#46/#96 the fixtures show
   Better lacks.
4. `feat: draw the map at 4x by default` — #76.
5. `docs: credit Better and Piotr; record our differences from Better` — README
   credit, a `FORK.md` (ours) with an "Active differences from Better" table,
   the sync procedure, AGENTS.md updated (Upstream section now points at Better;
   `bootstrap-sha` unchanged), `LICENSE.md` with Igloczek's MIT line next to
   Piotr's and Kanso Labs'.

Titles: `feat`, not `feat!`. The only feature dropped is the import from the
original integration and from v2 YAML, which no Robot Vacuum Map user can have
relied on: the integration never had the YAML platform, and its domain was never
the original's. Entries made by 0.13.x set up unchanged
(`tests/test_upgrade_from_0_13.py`). The release is a minor bump (0.14.0).

Screenshots in the PR bodies for 1 and 3 (map of the b108gl fixture
before/after, the new Repairs and the Force map update button), hosted on a
`pr-assets/<n>` branch as the brief describes.

## 4. Following Better afterwards

- Record the Better commit each sync reached in our `FORK.md` (start:
  `57e7ed8`).
- Sync = `git fetch better` + `git log <last>..better/master`, then cherry-pick
  with `-X find-renames` and `merge.directoryRenames=true` (git maps
  `better_xiaomi_cloud_map_extractor/` → `robot_vacuum_map/` because the files
  are otherwise identical), one sync PR per batch, `Co-authored-by` for each
  author. This only stays cheap if our copies of Better's files stay
  byte-identical apart from the listed differences: hence decision 1.
- Our proofs on hardware (b108gl) can go back to Better as pull requests, on the
  owner's go-ahead.

## Decisions

1. **Formatting.** Better's ruff settings are taken as they are: line length 120
   and its rule set, and `ruff format` no longer runs, so syncs stay cheap.
   Prettier still formats Markdown, YAML and JSON.
2. **Merge mode.** Each pull request is squash-merged. Later syncs cherry-pick
   from the `better` remote, and `FORK.md` records the last Better commit
   synced.
3. **Import from the original.** Dropped: `migration.py`, `flow/original.py`,
   `original_yaml.py`, `legacy.py`, `legacy_schema.py` and the v2 YAML import.
   The unique-id fill stays, in `unique_id.py`.
4. **Better's ruff rules** are taken, and the connector's waivers (`BLE001`,
   `DTZ005`, `S110`) are gone; Better's code passes without them.
5. **protobuf** stays out of the manifest. Nothing in the integration imports
   it; only `vacuum-map-parser-ijai` does, as the AGENTS.md trap records.
