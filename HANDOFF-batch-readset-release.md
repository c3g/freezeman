# Handoff: batched readset release

Started: 2026-12-14T11:57:24-05:00
Plan file (planning session): `/home/nislam/.claude/plans/i-m-looking-to-support-tingly-sparkle.md`. The full plan is copied below.

## Prompt for the Sonnet 5.5 session

You implement the approved plan below in two repos of the workspace `/home/nislam/Projects/freezeman-workspace`: `freezeman/` and `data-delivery-monitor/`.

1. Run the project lookup rule first, for each of the two repos. Read the skills that `AGENTS.md` names for the work (`freezeman-backend`, `freezeman-frontend`, and `freezeman-domain` references `delivery-files.md` and `backend-frontend.md`).
2. Use the start timestamp above for the time lines of the commits.
3. FreezeMan work goes on the branch `batch-readset-release` (already created from `origin/master`, it holds only this file). Remove this file in the first implementation commit.
4. Create the data-delivery-monitor branch `batch-readset-release` from `origin/main` with `--no-track`.
5. Order: Step 1 (DDM), Step 2 (FreezeMan backend), Step 3 (FreezeMan frontend), then Verification.
6. Ask before you run the container stack, a full test suite or a full build. Run only the dataset test module named in Verification.
7. Do not send requests to `*.genome.mcgill.ca`. Do not use real Globus credentials unless the user gives them for the optional DDM check.
8. Report the Open questions to the user. Do not guess the answers.
9. Commit and push only when the user asks.

---

# Batched readset release (FreezeMan + data-delivery-monitor)

## Context

Today a PM releases one dataset at a time on the dataset page (`ReadsetsListContent`). Each save calls `DatasetViewSet.set_release_status` and writes one `released_`/`recalled_` file per dataset. data-delivery-monitor (DDM) then does one Globus transfer, one ACL set and one set of emails per file. A run or a project often has many datasets, so the PM repeats the work and the client gets many emails.

Goal: the user selects datasets on the experiment run Datasets tab or on a new FreezeMan project Datasets tab, then clicks "Release all", "Block all" or (admin) "Reset all release status". FreezeMan sets every readset of each selected dataset and writes **one release file per Hercules project** with a list of datasets. DDM processes it as one action: one transfer, one ACL set, one email.

Decisions (from the user):
- One batch file per Hercules project. A single-dataset release becomes a batch of one.
- All trigger files (validation and release) use the new shape. DDM does not read the old single-dataset shape. Validation files hold one dataset.
- Batch actions: release all readsets, block all readsets, or (staff only) reset all readsets to Available, like "Reset All Release Status" on the dataset page. A block or a reset of a released readset is a recall. Per-readset choices stay on the dataset page.
- Ineligible datasets: the UI shows a warning dialog that lists them with the reason, then sends only the eligible ones.
- UI entry points: experiment run Datasets tab and FreezeMan project page.

triton reads only the API and is not affected. The service behind DDM `VALIDATED_ACTION_URL` gets the new shape in the POST body (see Open questions).

## New trigger file format

File name of all four kinds: `<action>_<external_project_id>_<timestamp>_<id>.json`, for example `released_P12345_2026-12-14_12-30-00_48213.json`. `<id>` is the integer from `get_unique_id()` (`fms_core/services/id_generator.py`, model `IdGenerator`). Each value is unique, so two files of the same project in the same second do not collide. Keep open mode `"x"` as a guard. The name no longer holds a dataset ID or a lane. DDM reads only the content, not the name. Keys of all four kinds:

```json
{
  "data_release_action": "released",
  "timestamp": "...",
  "external_project_id": "...",
  "project_names": ["..."],
  "project_principal_investigator": "...",
  "project_requestor_email": "...",
  "action_user_email": "...",
  "datasets": [
    {"run_id": 1, "run_name": "...", "dataset_id": 10, "lane": 1,
     "files": {"<DatasetFile.id>": {"readset_id": 5, "filepath": "..."}}}
  ]
}
```

A batch can hold datasets of more than one FreezeMan project under one Hercules project. `project_names` is the sorted list of the distinct FreezeMan project names of the datasets. It replaces `project_name`. A validation file holds one name.

## Step 1. data-delivery-monitor

Branch from `origin/main` with `--no-track`.

1. `action_data.py`:
   - Add `DatasetEntry(BaseModel)`: `run_id`, `run_name`, `dataset_id`, `lane`, `files: dict[DatasetFileID, DataFileEntry]`.
   - In `DataDeliveryAction`, replace `run_id`, `run_name`, `dataset_id`, `lane`, `files` with `datasets: list[DatasetEntry]` (min length 1).
   - Replace `project_name: str` with `project_names: list[str]` (min length 1).
   - No legacy parse. A file with the old shape fails to parse and is logged, as today.
   - Add a `files` property that merges the `files` of all datasets. `GlobusManager.on_released`, `on_recalled` and the counts in `process_info_file_action` keep working with no change.
   - Update `simple_label()` (Globus task label) and `DataDeliveryTriggerFile.__str__` for the list.
2. `http_request_manager.py`: no code change. `model_dump_json` now sends the `datasets` list (the `files` property is not serialized).
3. `notification.py`:
   - `pm_body_project_info`: show "Freezeman Project Names" from `project_names` (one name keeps the singular label).
   - `pm_body_dataset_info`: show only the dataset count and the file count (released, recalled or queued). Remove the dataset ID and run name lines.
   - Subjects of `notify_successful_release`, `notify_successful_recall`, `notify_pm_errors`, `notify_pm_queue`: replace `| Dataset <id>` with `| <n> Dataset(s)`.
   - `notify_pm_monitor_stopped`: replace "from dataset <id>" with the dataset count and the file count.
   - The client "Data Available" email needs no change: it shows only project data.
4. `globus_manager.py`: no logic change. Check that each use of `payload.files` reads the merged property.

## Step 2. FreezeMan backend

Branch from `origin/master` (freezeman is now on a detached HEAD) with `--no-track`. Paths are relative to `backend/`.

1. `fms_core/services/dataset.py`:
   - Change `create_validation_info_file` to write the new shape with one `datasets` item and the new file name. Its trigger rules do not change.
   - Put the project-level keys, the dataset entry, the file name and the `.tmp` then rename write in helpers that both writers call, so the shape and the name are defined in one place. Get the `<id>` of the file name from `get_unique_id()`. Do not use `uuid`.
   - Change `create_release_info_file(datasets_readsets: list[tuple[Dataset, list[Readset]]], releaser_obj, is_release_revocation)` to write the new format for one Hercules project. Refuse a list with more than one `external_id`.
   - Make `set_dataset_release_status` call it with a list of one item. Its rules and the "all readsets at once" check do not change.
   - Add `set_datasets_release_status(dataset_ids: list[int], release_status: ReleaseStatus, released_by: User)`:
     - Accept RELEASED, BLOCKED and AVAILABLE. Accept AVAILABLE only from a staff user (the UI shows the reset button only to admins). AVAILABLE clears `release_status_timestamp` and `released_by` and adds `AUTOMATED_COMMENT_DATASET_RELEASE_REVOKED`, like `set_dataset_release_status`.
     - Eligibility check of each dataset, all-or-nothing (the UI already removed ineligible ones): parent project with `external_id`, lane validated (no readset with `validation_status` AVAILABLE), and, for a non-staff user, no earlier release (`release_status_timestamp` is null on all readsets). This copies the `canUpdateReleaseStatus` rule of `ReadsetsListContent.tsx`.
     - In `transaction.atomic()`: set all readsets of each dataset with the same per-readset logic as `set_dataset_release_status` (timestamp, `released_by`, recall when RELEASED becomes BLOCKED). Add `AUTOMATED_COMMENT_DATASET_RELEASED` to each dataset.
     - Group the released readsets and the recalled readsets by `parent_project.external_id`. Call `create_release_info_file` once for each group. If a file write fails, raise, so the database changes roll back.
     - Known limit: if a second file write fails after a first file was renamed into place, the first file stays and DDM processes it. Write all `.tmp` files first, then rename them all, to make this window small.
     - Return per-dataset counts, errors and warnings, like the existing service.
   - Move the per-readset update into one helper that both services call, so the rules stay in one place.
2. `fms_core/viewsets/dataset.py`: add `@action(detail=False, methods=["post"]) set_release_status_batch`, body `{"dataset_ids": [...], "release_status": 0|1|2}`. Return 400 with the errors, else the counts.
3. `fms_core/tests/test_services/dataset_test.py`: add tests:
   - Batch release of 2 datasets of one Hercules project writes one file with 2 `datasets` entries (override `RELEASED_FILES_OUTPUT_PATH` to a temp dir).
   - Datasets of 2 Hercules projects write 2 files.
   - Two release files of the same project in the same second get different names.
   - Batch block of released readsets writes a `recalled_` file. Batch block of never-released readsets writes no file.
   - Batch reset to AVAILABLE by staff writes a `recalled_` file for released readsets. A non-staff reset is refused.
   - A non-validated dataset, a dataset with no parent project, and a non-staff re-release are refused, and nothing changes.
   - `set_dataset_release_status` still writes a valid file (batch of one).
   - `set_experiment_run_lane_validation_status` to PASSED writes a `validated_` file with one `datasets` item.

## Step 3. FreezeMan frontend

Paths are relative to `frontend/src/`.

1. `utils/api.ts`: add `datasets.setReleaseStatusBatch(datasetIDs, releaseStatus)` (POST `datasets/set_release_status_batch/`).
2. `components/datasets/DatasetTable.tsx`: keep the redux `PagedItemsTable` and `modules/datasetsTable` approach (no migration to `utils/tableHooks.tsx`). Change only:
   - Add a `project_id` prop with a fixed filter on `DATASET_FILTER_KEYS[DatasetColumnID.PROJECT]`, like the existing `run_id`. Hide the PROJECT column when it is set.
   - Add a `selectable` prop. With it, pass `selection` (`PagedItemTableSelection`) to `PagedItemsTable` and keep `defaultSelection` and `exceptedItems` in local state from `onSelectionChanged`. Follow an existing user, for example `components/projects/ProjectsAssociatedSamples.tsx`.
   - Clear the selection when the filters or the fixed filter change.
   - Show the batch buttons above the table when `selectable` is set.
3. New `components/datasets/DatasetBatchReleaseButtons.tsx`:
   - Props: `defaultSelection`, `exceptedItems`, the selected count (from `pagedItems.totalCount`), the `FilterSet` of the table (fixed filters plus filters) and an `onDone` callback that calls `refreshPageCallback` and clears the selection.
   - "Release all" and "Block all" buttons, and "Reset all release status" for admins (`is_staff`). Disabled when nothing is selected.
   - Resolve the selection to dataset objects: `api.datasets.list` with `serializeFilterParamsWithDescriptions` (`components/pagedItemsTable/serializeFilterParamsTS.ts`) of the table filters, plus `smartQuerySetLookup("id", defaultSelection, exceptedItems)` (`utils/functions.ts`), and a limit of the selected count.
   - Compute eligibility on the client from the `Dataset` fields (`external_project_id`, `validation_status`, `latest_release_update`, current user `is_staff`). Use the same rule as the backend.
   - Open a confirm `Modal`: the count to release or block, grouped by Hercules project, and a warning list of the ineligible datasets with the reason. "Proceed" sends only the eligible IDs. If no dataset is eligible, disable "Proceed".
   - On success, notify and refresh the table. On error, show `notifyError` with the backend errors.
4. `components/experimentRuns/ExperimentRunsDetailContent.tsx`: pass `selectable` to `DatasetTable`.
5. `components/projects/ProjectsDetailedContent.tsx`: add a "Datasets" tab with `<DatasetTable project_id={project.id} selectable />`.
6. Keep `ReadsetsListContent.tsx` as it is.

## Deployment order

Neither side reads the other's old shape, so do one cutover:
1. Make sure the validation and release trigger folders hold no pending `.json` file (all in `archive/`). Pause validations and releases.
2. Stop DDM. Deploy FreezeMan. Deploy and start DDM.
3. The service behind `VALIDATED_ACTION_URL` accepts the new body before the cutover.

## Verification

1. DDM, in a scratchpad script (remove it after):
   - Parse a new `validated_` file and a new batch `released_` file with `DataDeliveryTriggerFile`. Check that an old-shape file fails to parse.
   - Check that `payload.files` merges all datasets and that the POST body of a `validated_` file holds `datasets`.
   - Render each `Notification` body with `_notify` patched to capture the text.
   - Run `pre-commit run --all-files` in the DDM venv.
2. FreezeMan backend: `exec dev sh -c 'cd backend && pytest fms_core/tests/test_services/dataset_test.py'` in the container stack.
3. FreezeMan frontend: `npm run build` and the type check (see `freezeman-frontend` checks).
4. End to end in the container stack (no Globus): set `FMS_RELEASED_FILES_PATH` to a local folder. On a run with validated lanes, select 2 datasets plus 1 non-validated dataset, check the warning dialog, release. Check that one `released_` file is written with 2 datasets. Then block one released dataset as admin, check the `recalled_` file. Repeat on the project Datasets tab. Check select-all across pages and a filter change (selection resets). Check that the Datasets list page (`DatasetsListContent`) shows no selection column.
5. Optional: run DDM against the local trigger folder with a beta config (Globus credentials from the user) to check one transfer and one email for the batch.

## Open questions

- Which service is behind DDM `VALIDATED_ACTION_URL`, and who changes it to read `datasets[0]` instead of the top-level `run_id`, `dataset_id`, `lane`, `files`, and `project_names` instead of `project_name`? It is not in this workspace.

- Check that no script or person on the C3G hosts reads `<dataset_id>_<lane>` from the trigger file names (for example a cleanup or a search in `archive/`).

## Handoff (after approval)

1. In `freezeman/`: run `git fetch origin`. Create `batch-readset-release` with `git switch -c batch-readset-release --no-track origin/master`.
2. Write the handoff file `HANDOFF-batch-readset-release.md` at the freezeman root: this plan plus the Sonnet prompt (goal, start timestamp, files, steps, verification, open questions, project lookup rule first).
3. Ask the user about co-authorship, then commit only that file.
4. Sonnet implements in a new session: DDM branch from `origin/main`, then the FreezeMan changes on this branch. Sonnet removes the handoff file before the PR.

## Follow-ups

- Update `.agents/skills/freezeman-domain/references/delivery-files.md` (file keys, new action, new UI). The sandbox blocks writes there, so the user edits it or allows it.
