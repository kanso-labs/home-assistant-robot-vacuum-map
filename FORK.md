# Robot Vacuum Map and Better Xiaomi Cloud Map Extractor

Robot Vacuum Map is built on
[Better Xiaomi Cloud Map Extractor](https://github.com/Igloczek/better-xiaomi-cloud-map-extractor),
Bartek Igielski's ([Igloczek](https://github.com/Igloczek)) hard fork of Piotr
Machowski's
[Xiaomi Cloud Map Extractor](https://github.com/PiotrMachowski/Home-Assistant-custom-components-Xiaomi-Cloud-Map-Extractor).
Its integration is Better's, renamed, with the differences below. This file
records them, and how changes come in from Better.

**Last synced Better commit: `53cff4e`** (Better 1.7.0). Update it with every
sync.

**Taken ahead of the next sync: `508b0d5`**, which keeps the login of a removed
entry out of storage. It comes after `53cff4e`, so the next sync lists it again:
skip it there, and remove this paragraph once the last synced commit is past it.
It was taken without the parts that import from Xiaomi Cloud Map Extractor, as
the table below says.

## How Robot Vacuum Map came to be built on Better

Robot Vacuum Map began as its own copy of Piotr Machowski's v3.0.0-alpha-24,
`688fe3e`, the commit Better starts from too. Up to 0.13.8 it carried its own
fixes; Better had gone further on the same base, with a sturdier cloud login and
session, repairs and health diagnostics, and live data for more Xiaomi models.
The integration was rebased on Better 1.0.20, and Robot Vacuum Map's own work
re-applied on top, in five pull requests:

1. The integration replaced by Better's, renamed.
2. The vacuum's status and position read from Xiaomi Home.
3. The S20+'s own drawing kept on top of Better's.
4. The map drawn at 4x by default.
5. This file, the credits and the licence.

Entries created by 0.13.x set up unchanged on it, with the same entity ids, and
`tests/test_upgrade_from_0_13.py` holds them to that. The sync with Better
1.7.0, after 0.14.2, is held to the same by `tests/test_upgrade_from_0_14.py`.

## Active differences from Better

Everything here is a deliberate difference. Anything else in
`custom_components/robot_vacuum_map/` and `tests/` that differs from Better,
past the rename, is a mistake to put right at the next sync.

| What                         | Better                                                                                                          | Robot Vacuum Map                                                                                                                                                                                                                                                                                                                                                                                                                                                     | Where                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| ---------------------------- | --------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Identity                     | Domain `better_xiaomi_cloud_map_extractor`, its own name, icon and issue tracker                                | Domain `robot_vacuum_map`, named Robot Vacuum Map, with this repository's brand images, codeowners and issue tracker                                                                                                                                                                                                                                                                                                                                                 | Every file, by the rename; `const.py` `NAME`; `manifest.json`; `issues.py` `ISSUES_URL`, `REPORT_URL` and `REQUEST_SUPPORT_URL`, which open a blank issue here, and the `map_unreadable` text that names what to attach; `brand/`                                                                                                                                                                                                                                                                                                                                                                                               |
| Moving from the original     | Imports entries, entities and the stored session from Xiaomi Cloud Map Extractor, and the v2 YAML camera        | None of it. Robot Vacuum Map has always had a domain of its own, and its users come from its own 0.13.x. Entries without a unique id still get their MAC as one, and entities still follow a vacuum's new device id                                                                                                                                                                                                                                                  | `migration.py`, `flow/original.py`, `original_yaml.py`, `legacy.py` and `legacy_schema.py` left out; the camera's YAML platform removed; their calls out of `__init__.py`, `coordinator.py`, `config_flow.py` and `flow/login.py`; `unique_id.py`, which keeps `async_fill_unique_id` and `async_follow_device_id` from `migration.py`; their strings out of `translations/en.json`; from `508b0d5`, `import_receipt`, `record_import` and `PENDING_SESSIONS` out of `store.py`, and the import's preparation and recovery out of `__init__.py`, whose health code `imported_session_save_failed` is `session_save_failed` here |
| Xiaomi Home                  | Not read                                                                                                        | When Xiaomi Home has the vacuum, the map's device names its device as `via_device_id`, the S20+'s status and live properties are read from its entities, and each position it reports redraws it                                                                                                                                                                                                                                                                     | `xiaomi_home.py`; `vacuum_xiaomi_extended.py`; hooks in `__init__.py`, `entity.py`, `types.py`, `coordinator.py` (`async_redraw`), `connector/__init__.py` (`redraw`, `position_property`), `connector/model.py`, `vacuums/base/model.py`, `vacuums/base/vacuum_base.py`                                                                                                                                                                                                                                                                                                                                                        |
| The S20+'s drawing           | Position, path, rooms, and each restricted area once, from the map                                              | As Better, and: 2-11 and 2-12 replace the map's areas and walls, the robot sits on its dock while docked, mop runs drawn apart, downloads only when an index moves, raw properties in diagnostics                                                                                                                                                                                                                                                                    | `vacuum_xiaomi_extended.py`, `xiaomi_miot_extended.py`; `platforms.py` picks `ExtendedXiaomiCloudVacuum` for the Xiaomi format                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| The qv41cn                   | Its extra map layer is not read                                                                                 | The pixels it marks unreachable are cleared                                                                                                                                                                                                                                                                                                                                                                                                                          | `xiaomi_miot_extended.py`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| Default scale                | A new entry draws at scale 1                                                                                    | A new entry draws at 4, with the elements' sizes multiplied to match                                                                                                                                                                                                                                                                                                                                                                                                 | `const.py` `DEFAULT_IMAGE_SCALE`; `defaults.py`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| Key order                    | `icons.json` and `translations/en.json` in Better's order                                                       | Ordered by name, as the kanso-labs conventions require                                                                                                                                                                                                                                                                                                                                                                                                               | `icons.json`, `translations/en.json`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| Requirements                 | As Better pins them                                                                                             | As `AGENTS.md` describes: Home Assistant's own pins taken as minimums, every other one exact, protobuf left out                                                                                                                                                                                                                                                                                                                                                      | `manifest.json`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| Tests                        | `pytest-homeassistant-custom-component`                                                                         | Home Assistant's own `pytest-homeassistant`, so `pytest_homeassistant_custom_component` reads `pytest_homeassistant`; tests of what was left out are left out too, those of its scripts, workflows and oldest Home Assistant among them; `test_manifest_requirements.py` holds the manifest to the row above and reads `pyproject.toml`; `test_private_homeassistant_api.py` allows this repository's modules the names they override; Prettier formats the fixtures | `tests/`, `harness.py` among them; `test_brand.py`, `test_upgrade_from_0_13.py`, `test_upgrade_from_0_14.py` and `former_releases.py`, `test_connector_config_repr.py`, and the tests of the rows above, with `xiaomi_cleaning.py` and `xiaomi_home_vacuum.py`, are this repository's own                                                                                                                                                                                                                                                                                                                                       |
| Tooling and repository files | Better's workflows, scripts, agent skills, triage and bug-report tooling, `CHANGELOG.md`, `ROADMAP.md`, `docs/` | None of them. This repository keeps its own release-please, Renovate, mise and uv setup, workflows, `AGENTS.md`, `CHANGELOG.md`, `README.md` and `blueprints/`, which Better removed in `585009f` but users here import by URL                                                                                                                                                                                                                                       | The repository root                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |

The additions sit in modules of their own wherever they can, so that Better's
`vacuum_xiaomi.py` and `xiaomi_miot.py` stay byte for byte as Better has them,
past the rename. `ExtendedXiaomiCloudVacuum` changes Better's class only through
the hooks it already has (`_read_lan`, `_read_state`, `_prepare_get_map`,
`_download_object`, `_parse_cache_extra`, `map_data_parser`, `get_map`,
`should_update_map`), and on a model it does not cover it behaves exactly as
Better's does. `tests/test_live_position_end_to_end.py` runs setup, the
connector and its update policy for real, so it fails when a sync leaves one of
the hooks defined but no longer reached.

## Syncing from Better

A sync brings Better's commits since the last synced one, as one pull request
per batch.

1. Fetch Better, and list what it has that was not synced:

   ```shell
   git remote add better https://github.com/Igloczek/better-xiaomi-cloud-map-extractor.git  # once
   git fetch better
   git log --oneline 53cff4e..better/master -- custom_components tests
   ```

   Leave out any commit the top of this file says was taken ahead.

2. Cherry-pick each commit that touches the integration or its tests. Git maps
   `custom_components/better_xiaomi_cloud_map_extractor/` onto
   `custom_components/robot_vacuum_map/` because the files are otherwise the
   same:

   ```shell
   git -c merge.directoryRenames=true cherry-pick -X find-renames <commit>
   ```

   Then replace `better_xiaomi_cloud_map_extractor` with `robot_vacuum_map` in
   what the commit added, and `pytest_homeassistant_custom_component` with
   `pytest_homeassistant` in its tests.

3. Resolve what conflicts against the table above. A change to `en.json` or
   `icons.json` always conflicts, because the keys are in another order: take
   Better's new strings and order the keys by name again. A change to something
   the table says was left out is left out. A change to a file with a hook in it
   keeps the hook.
4. Leave out Better's repository files (its workflows, scripts, `.agent/`,
   `CHANGELOG.md`, `ROADMAP.md`, `TRIAGE.md`, `docs/`), and its version bumps to
   `manifest.json`: release-please writes the version here.
5. Compare the result with Better at the last commit taken, renamed the same
   way. Every difference left in `custom_components/robot_vacuum_map/` and
   `tests/` must be in the table above.
6. Run `uv run ruff check` and `uv run pytest`, and update the last synced
   commit at the top of this file.
7. Credit each Better author with a `Co-authored-by:` trailer, as `AGENTS.md`
   asks of every ported change. A sync that changes how an installed integration
   behaves is titled `fix:` or `feat:`, so that it releases.

What this repository proves on hardware, such as the S20+'s drawing, can go back
to Better as a pull request, on the account owner's go-ahead.
