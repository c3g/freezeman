import React, { useCallback, useMemo, useState } from "react"
import { Button, Modal, Space } from "antd"
import { useAppDispatch } from "../../hooks"
import { useCurrentUser } from "../../hooks/useCurrentUser"
import api from "../../utils/api"
import { smartQuerySetLookup } from "../../utils/functions"
import { FilterSet } from "../../models/paged_items"
import { FMSDataset, ReleaseStatus, ValidationStatus } from "../../models/fms_api_models"
import serializeFilterParamsWithDescriptions from "../pagedItemsTable/serializeFilterParamsTS"
import { notifyError, notifySuccess } from "../../modules/notification/actions"
import { INFINITE_DURATION } from "../../modules/notification/models"

const ACTION_LABELS = {
  [ReleaseStatus.RELEASED]: { button: "Release all", verb: "Release" },
  [ReleaseStatus.BLOCKED]: { button: "Block all", verb: "Block" },
  [ReleaseStatus.AVAILABLE]: { button: "Reset all release status", verb: "Reset the release status of" },
} as const

/**
 * Return the reason why a dataset cannot get a batch release action, or undefined if it can.
 * It copies the backend rule of `set_datasets_release_status` and the `canUpdateReleaseStatus`
 * rule of `ReadsetsListContent`.
 */
function getIneligibilityReason(dataset: FMSDataset, isAdmin: boolean): string | undefined {
  if (!dataset.external_project_id) {
    return "Its project has no external project ID"
  }
  if (dataset.readset_count === 0) {
    return "It has no readset"
  }
  if (dataset.validation_status === ValidationStatus.AVAILABLE) {
    return "Its lane is not validated"
  }
  if (!isAdmin && dataset.latest_release_update) {
    return "Its release status was already set and only an admin can change it"
  }
  return undefined
}

export interface DatasetBatchReleaseButtonsProps {
  defaultSelection: boolean
  exceptedItems: React.Key[]
  selectedCount: number
  /** Fixed filters and filters of the table. */
  filters: FilterSet
  /** Called after a successful batch, to refresh the table and clear the selection. */
  onDone: () => void
}

function DatasetBatchReleaseButtons({
  defaultSelection,
  exceptedItems,
  selectedCount,
  filters,
  onDone,
}: DatasetBatchReleaseButtonsProps) {
  const dispatch = useAppDispatch()
  const user = useCurrentUser()
  const isAdmin = user ? user.is_staff : false

  const [pendingStatus, setPendingStatus] = useState<ReleaseStatus>()
  const [selectedDatasets, setSelectedDatasets] = useState<FMSDataset[]>([])
  const [isResolving, setIsResolving] = useState(false)
  const [isSubmitting, setIsSubmitting] = useState(false)

  const openConfirmation = useCallback(
    async (releaseStatus: ReleaseStatus) => {
      setIsResolving(true)
      try {
        const { data } = await dispatch(
          api.datasets.list({
            ...serializeFilterParamsWithDescriptions(filters),
            ...smartQuerySetLookup(
              "id",
              defaultSelection,
              exceptedItems.map((id) => Number(id)),
            ),
            limit: selectedCount,
          }),
        )
        setSelectedDatasets(data.results)
        setPendingStatus(releaseStatus)
      } catch (error) {
        dispatch(
          notifyError({
            id: "BATCH_RELEASE_LOAD_DATASETS_ERROR",
            title: "Failed to load the selected datasets",
            description: error instanceof Error ? error.message : String(error),
            duration: INFINITE_DURATION,
          }),
        )
      } finally {
        setIsResolving(false)
      }
    },
    [defaultSelection, dispatch, exceptedItems, filters, selectedCount],
  )

  const { eligibleDatasets, ineligibleDatasets } = useMemo(() => {
    const eligibleDatasets: FMSDataset[] = []
    const ineligibleDatasets: { dataset: FMSDataset; reason: string }[] = []
    for (const dataset of selectedDatasets) {
      const reason = getIneligibilityReason(dataset, isAdmin)
      if (reason) {
        ineligibleDatasets.push({ dataset, reason })
      } else {
        eligibleDatasets.push(dataset)
      }
    }
    return { eligibleDatasets, ineligibleDatasets }
  }, [isAdmin, selectedDatasets])

  const eligibleReadsetCount = useMemo(
    () => eligibleDatasets.reduce((total, dataset) => total + dataset.readset_count, 0),
    [eligibleDatasets],
  )

  const eligibleSummaryByProject = useMemo(() => {
    const summaries: Record<
      string,
      { externalProjectName?: string; datasetCount: number; projectNames: Set<string> }
    > = {}
    for (const dataset of eligibleDatasets) {
      const summary = (summaries[dataset.external_project_id] ??= {
        externalProjectName: dataset.external_project_name ?? undefined,
        datasetCount: 0,
        projectNames: new Set<string>(),
      })
      summary.datasetCount += 1
      summary.projectNames.add(dataset.project_name)
    }
    return summaries
  }, [eligibleDatasets])

  const closeConfirmation = useCallback(() => {
    setPendingStatus(undefined)
    setSelectedDatasets([])
  }, [])

  const submit = useCallback(async () => {
    if (pendingStatus === undefined) return
    setIsSubmitting(true)
    try {
      await dispatch(
        api.datasets.setReleaseStatusBatch(
          eligibleDatasets.map((dataset) => dataset.id),
          pendingStatus,
        ),
      )
      dispatch(
        notifySuccess({
          id: "BATCH_RELEASE_STATUS_SUCCESS",
          title: `${ACTION_LABELS[pendingStatus].button}: ${eligibleDatasets.length} dataset(s) updated`,
          duration: 5,
        }),
      )
      closeConfirmation()
      onDone()
    } catch (error) {
      const apiError = error as { data?: { errors?: string[] }, message?: string } | undefined
      const backendErrors = apiError?.data?.errors
      dispatch(
        notifyError({
          id: "BATCH_RELEASE_STATUS_ERROR",
          title: "Failed to update release statuses",
          description: backendErrors
            ? backendErrors.join("\n")
            : String(apiError?.data ?? apiError?.message ?? error),
          duration: INFINITE_DURATION,
        }),
      )
    } finally {
      setIsSubmitting(false)
    }
  }, [closeConfirmation, dispatch, eligibleDatasets, onDone, pendingStatus])

  const noSelection = selectedCount === 0
  const label = pendingStatus === undefined ? undefined : ACTION_LABELS[pendingStatus]

  return (
    <>
      <Space>
        <Button
          disabled={noSelection}
          loading={isResolving}
          onClick={() => openConfirmation(ReleaseStatus.RELEASED)}
        >
          {ACTION_LABELS[ReleaseStatus.RELEASED].button}
        </Button>
        <Button
          disabled={noSelection}
          loading={isResolving}
          onClick={() => openConfirmation(ReleaseStatus.BLOCKED)}
        >
          {ACTION_LABELS[ReleaseStatus.BLOCKED].button}
        </Button>
        {isAdmin && (
          <Button
            danger
            disabled={noSelection}
            loading={isResolving}
            onClick={() => openConfirmation(ReleaseStatus.AVAILABLE)}
          >
            {ACTION_LABELS[ReleaseStatus.AVAILABLE].button}
          </Button>
        )}
        {`${selectedCount} Dataset${selectedCount === 1 ? "" : "s"} Selected`}
      </Space>
      <Modal
        open={pendingStatus !== undefined}
        title={label ? `${label.button}?` : undefined}
        okText="Proceed"
        okButtonProps={{ disabled: eligibleDatasets.length === 0, loading: isSubmitting }}
        onOk={submit}
        onCancel={closeConfirmation}
      >
        {label && (
          <>
            <p>
              {label.verb} all {eligibleReadsetCount} readset
              {eligibleReadsetCount === 1 ? "" : "s"} of {eligibleDatasets.length} dataset
              {eligibleDatasets.length === 1 ? "" : "s"}.
            </p>
            <ul>
              {Object.entries(eligibleSummaryByProject).map(
                ([externalProjectID, { externalProjectName, datasetCount, projectNames }]) => (
                  <li key={externalProjectID}>
                    {externalProjectName
                      ? `${externalProjectName} [${externalProjectID}]`
                      : externalProjectID}{" "}
                    ({[...projectNames].sort().join(", ")}): {datasetCount} dataset
                    {datasetCount === 1 ? "" : "s"}
                  </li>
                ),
              )}
            </ul>
            {ineligibleDatasets.length > 0 && (
              <>
                <p>
                  <strong>
                    Warning: {ineligibleDatasets.length} selected dataset
                    {ineligibleDatasets.length === 1 ? " is" : "s are"} not eligible and will be
                    skipped.
                  </strong>
                </p>
                <ul>
                  {ineligibleDatasets.map(({ dataset, reason }) => (
                    <li key={dataset.id}>
                      Dataset {dataset.id} ({dataset.run_name}, lane {dataset.lane}): {reason}
                    </li>
                  ))}
                </ul>
              </>
            )}
          </>
        )}
      </Modal>
    </>
  )
}

export default DatasetBatchReleaseButtons
