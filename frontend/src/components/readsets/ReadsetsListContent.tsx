import React, { useCallback, useEffect, useMemo, useState } from "react"
import AppPageHeader from "../AppPageHeader"
import PageContent from "../PageContent"
import ReadsetTableActions from "../../modules/readsetsTable/actions"
import PagedItemsTable, { PagedItemsActionsCallbacks } from "../pagedItemsTable/PagedItemsTable";
import FilterPanel from "../filters/filterPanel/FilterPanel";
import FiltersBar from "../filters/filtersBar/FiltersBar";
import { useAppDispatch, useAppSelector } from "../../hooks";
import { selectReadsetsByID, selectReadsetsTable } from "../../selectors";
import { ObjectWithReadset, useReadsetColumnDefinitions, READSET_COLUMN_FILTERS, READSET_FILTER_KEYS, ReadsetColumnID } from "./ReadsetsTableColumns";
import { Dataset, Readset } from "../../models/frontend_models";
import { usePagedItemsActionsCallbacks } from "../pagedItemsTable/usePagedItemsActionCallbacks";
import { useFilteredColumns } from "../pagedItemsTable/useFilteredColumns";
import { useItemsByIDToDataObjects } from '../pagedItemsTable/useItemsByIDToDataObjects'
import { Button, Popconfirm, Popover, Spin, Tooltip } from "antd";
import { ValidationStatus } from "../../modules/experimentRunLanes/models";
import { MinusCircleTwoTone, PlusCircleTwoTone } from "@ant-design/icons";
import { createFixedFilter, FilterSet } from "../../models/paged_items";
import { FILTER_TYPE } from "../../constants";
import { setColumnWidths } from "../pagedItemsTable/tableColumnUtilities";
import { ReleaseStatus } from "../../models/fms_api_models";
import { ReadsetMetricContent } from "./ReadsetMetricContent";
import api from "../../utils/api";
import produce from "immer";
import { useCurrentUser } from "../../hooks/useCurrentUser";
import { notifyError, notifySuccess } from "../../modules/notification/actions";
import { INFINITE_DURATION } from "../../modules/notification/models";

const RELEASE_STATUS_STRING = {
    [ReleaseStatus.RELEASED]: 'Released',
    [ReleaseStatus.BLOCKED]: 'Blocked',
    [ReleaseStatus.AVAILABLE]: 'Available',
} as const
const NEW_RELEASE_STATUS_COLOR = {
    [ReleaseStatus.RELEASED]: 'green',
    [ReleaseStatus.BLOCKED]: 'red',
    [ReleaseStatus.AVAILABLE]: '#1890ff',
} as const
const OPPOSITE_STATUS = {
    [ReleaseStatus.AVAILABLE]: ReleaseStatus.RELEASED,
    [ReleaseStatus.RELEASED]: ReleaseStatus.BLOCKED,
    [ReleaseStatus.BLOCKED]: ReleaseStatus.RELEASED,
} as const


interface ReadsetsListContentProps {
    dataset: Dataset
    laneValidationStatus: ValidationStatus
    refreshDataset: () => Promise<void>
}

const ReadsetsListContent = ({ dataset, laneValidationStatus, refreshDataset }: ReadsetsListContentProps) => {
    const user = useCurrentUser()
    const isAdmin = user ? user.is_staff : false
    const expandableContent = ReadsetMetricContent()
    const readsetTableState = useAppSelector(selectReadsetsTable)
    const readsetTableCallbacks = usePagedItemsActionsCallbacks(ReadsetTableActions)
    const dispatch = useAppDispatch()
    const { filters } = readsetTableState

    // For this table, there is a single PagedItems redux state. We need to reset the paged items
    // state whenever a new dataset is selected by the user. This component keeps track of the
    // last dataset that was loaded so that it can detect when it has received a new dataset
    // and has to flush the state.
    useEffect(() => {
        dispatch(ReadsetTableActions.resetPagedItems())
        dispatch(ReadsetTableActions.setFixedFilter(createFixedFilter(FILTER_TYPE.INPUT_OBJECT_ID, 'dataset__id', dataset.id.toString())))
        dispatch(ReadsetTableActions.listPage(1))
    }, [dataset.id, dispatch])

    const [isLoading, setIsLoading] = useState<boolean>(false)
    const laneValidated = laneValidationStatus === ValidationStatus.PASSED || laneValidationStatus === ValidationStatus.FAILED
    // admins can always update release status if the dataset is validated as long as the status is not being changed (isLoading)
    const canUpdateReleaseStatus = laneValidated && (!dataset.latest_release_update || isAdmin) && !isLoading

    const releaseStatusManager = useReleaseStatusManager(dataset.id)

    const renderReleaseStatus = useCallback((_: any, { readset }: ObjectWithReadset) => {
        const readsetStatus = releaseStatusManager.readsetReleaseStates[readset.id]
        if (readsetStatus) {
            return <ReleaseStatusButton
                readsetStatus={readsetStatus}
                disabled={!canUpdateReleaseStatus}
                onClick={() => {
                    const { id } = readset
                    releaseStatusManager.toggleReleaseStatus(id)
                }}
            />
        } else {
            return <Spin />
        }
    }, [canUpdateReleaseStatus, releaseStatusManager])
    const columns = useColumns(filters, readsetTableCallbacks, renderReleaseStatus)


    const extraButtons = useMemo(() => {
        const readsetStates = Object.values(releaseStatusManager.readsetReleaseStates).reduce<NonNullable<ReleaseStatusManagerState[Readset["id"]]>[]>((readsetStates, readsetState) =>  {
            if (readsetState) {
                readsetStates.push(readsetState)
            }
            return readsetStates
        }, [])

        const allReadsetsReleased =          readsetStates.every((readsetState) => getCurrentReleaseStatus(readsetState) === ReleaseStatus.RELEASED)
        const allReadsetsBlocked =           readsetStates.every((readsetState) => getCurrentReleaseStatus(readsetState) === ReleaseStatus.BLOCKED)
        const allReadsetsAvailable =         readsetStates.every((readsetState) => getCurrentReleaseStatus(readsetState) === ReleaseStatus.AVAILABLE)
        const allReadsetsReleasedOrBlocked = readsetStates.every((readsetState) => getCurrentReleaseStatus(readsetState) !== ReleaseStatus.AVAILABLE)
        const someReadsetsChangedStatus =    readsetStates.some((readsetState) => readsetState.new !== undefined)

        const releaseAllEnabled =   canUpdateReleaseStatus && !allReadsetsReleased
        const blockAllEnabled =     canUpdateReleaseStatus && !allReadsetsBlocked
        const availableAllEnabled = canUpdateReleaseStatus && !allReadsetsAvailable && isAdmin
        const undoChangesEnabled =  canUpdateReleaseStatus && someReadsetsChangedStatus
        const saveChangesEnabled =  canUpdateReleaseStatus && someReadsetsChangedStatus && (
            // normal user
            (!isAdmin && allReadsetsReleasedOrBlocked)
            ||
            // admin
            (isAdmin && (allReadsetsReleasedOrBlocked || allReadsetsAvailable))
        )

        let newReleaseCount = 0
        let newBlockCount = 0
        let newAvailableCount = 0
        for (const readsetStatus of readsetStates) {
            switch (readsetStatus.new) {
                case ReleaseStatus.RELEASED:
                    newReleaseCount++
                    break
                case ReleaseStatus.BLOCKED:
                    newBlockCount++
                    break
                case ReleaseStatus.AVAILABLE:
                    newAvailableCount++
                    break
            }
        }
        const popconfirmTitle = [
            `From the selected dataset readsets:`,
            newReleaseCount > 0 ? `${newReleaseCount} will be released` : '',
            newBlockCount > 0 ? `${newBlockCount} will be blocked` : '',
            newAvailableCount > 0 ? `${newAvailableCount} will be made available` : '',
            `Do you want to save these changes?`
        ].map((str, index) => <div key={index}>{str}</div>)

        return <div>
            <Button
                style={{ margin: 6 }}
                onClick={() => {
                    releaseStatusManager.setAllReleaseStatus(ReleaseStatus.RELEASED)
                }}
                disabled={!releaseAllEnabled}>
                Release All
            </Button>
            <Button
                style={{ margin: 6 }}
                onClick={() => {
                    releaseStatusManager.setAllReleaseStatus(ReleaseStatus.BLOCKED)
                }}
                disabled={!blockAllEnabled}>
                Block All
            </Button>
            <Button
                style={{ margin: 6 }}
                onClick={() => {
                    releaseStatusManager.undoChanges()
                }}
                disabled={!undoChangesEnabled}>
                Undo Changes
            </Button>
            { !saveChangesEnabled && canUpdateReleaseStatus && !isAdmin
            ? <Popover content={"All dataset readsets need to be released or blocked to save changes."}>
                <Button
                style={{ margin: 6 }}
                type={"primary"}
                disabled={!saveChangesEnabled}>
                    Save Changes
                </Button>
            </Popover>
            : <Popconfirm
                title={popconfirmTitle}
                onConfirm={async () => {
                    setIsLoading(true)
                    await releaseStatusManager.updateReleaseStatus()
                    await refreshDataset()
                    setIsLoading(false)
                }}
                disabled={!saveChangesEnabled}
                icon={null}
            >
                <Button
                style={{ margin: 6 }}
                type={"primary"}
                disabled={!saveChangesEnabled}>
                    Save Changes
                </Button>
            </Popconfirm>}
            {isAdmin && <Button
                    style={{ margin: 6 }}
                    onClick={() => {
                        releaseStatusManager.setAllReleaseStatus(ReleaseStatus.AVAILABLE)
                    }}
                    disabled={!availableAllEnabled}>
                    Reset All Release Status
                </Button>}
        </div>
    },
    [canUpdateReleaseStatus, isAdmin, refreshDataset, releaseStatusManager])

    const mapContainerIDs = useItemsByIDToDataObjects(selectReadsetsByID, wrapReadset)

    return <div>
        <AppPageHeader title="Readsets" />
        <PageContent>
            {Object.keys(filters).length > 0 &&
                <FilterPanel
                    descriptions={[]}
                    filters={filters}
                    setFilter={readsetTableCallbacks.setFilterCallback}
                    setFilterOption={readsetTableCallbacks.setFilterOptionsCallback}
                />
            }
            <div style={{
                display: 'flex',
                justifyContent: 'space-between'
            }}>
                {extraButtons}
                <FiltersBar filters={filters} clearFilters={readsetTableCallbacks.clearFiltersCallback} />
            </div>
            <PagedItemsTable<ObjectWithReadset>
                expandable={expandableContent}
                columns={columns}
                getDataObjectsByID={mapContainerIDs}
                pagedItems={readsetTableState}
                usingFilters={false}
                {...readsetTableCallbacks}
                initialLoad={false}
            />
        </PageContent>
    </div>
}

export default ReadsetsListContent

function getCurrentReleaseStatus(readsetStatus: NonNullable<ReleaseStatusManagerState[Readset["id"]]>) {
    return readsetStatus.new ?? readsetStatus.old
}

type ReleaseStatusManagerState = Record<
    Readset["id"],
    {
        // the current release status in the database
        old: ReleaseStatus,
        // the potential new release status that the user has selected
        new: ReleaseStatus | undefined
    } | undefined
>
function useReleaseStatusManager(datasetID: Dataset["id"]) {
    const [readsetReleaseStates, setReadsetReleaseStates] = useState<ReleaseStatusManagerState>({})
    const dispatch = useAppDispatch()

    useEffect(() => {
        dispatch(api.readsets.list({ dataset__id__in: datasetID, limit: 10000 })).then((readsets) => {
            const newReadsetReleaseStates = readsets.data.results.reduce<typeof readsetReleaseStates>((acc, readset) => {
                acc[readset.id] = { old: readset.release_status, new: undefined }
                return acc
            }, {})
            setReadsetReleaseStates(newReadsetReleaseStates)
        })
    }, [datasetID, dispatch])

    const setAllReleaseStatus = useCallback((newReleaseStatus: ReleaseStatus) => {
        setReadsetReleaseStates(produce((readsetReleaseStates) => {
            for (const key in readsetReleaseStates) {
                const readsetStatus = readsetReleaseStates[key]
                if (readsetStatus) {
                    readsetStatus.new = readsetStatus.old !== newReleaseStatus
                        ? newReleaseStatus
                        : undefined
                }
            }
        }))
    }, [])

    const toggleReleaseStatus = useCallback((id: Readset["id"]) => {
        setReadsetReleaseStates(produce((readsetReleaseStates) => {
            const readsetStatus = readsetReleaseStates[id]
            if (readsetStatus) {
                const newReleaseStatus = OPPOSITE_STATUS[getCurrentReleaseStatus(readsetStatus)]
                readsetStatus.new = readsetStatus.old !== newReleaseStatus
                    ? newReleaseStatus
                    : undefined
            }
        }))
    }, [])

    const undoChanges = useCallback(() => {
        setReadsetReleaseStates(produce((readsetReleaseStates) => {
            for (const key in readsetReleaseStates) {
                const releaseStatus = readsetReleaseStates[key]
                if (releaseStatus) {
                    releaseStatus.new = undefined
                }
            }
        }))
    }, [])

    const updateReleaseStatus = useCallback(async () => {
        const finalNewReleaseStates: Record<Readset["id"], ReleaseStatus> = {}
        for (const key in readsetReleaseStates) {
            const readsetStatus = readsetReleaseStates[key]
            if (
                readsetStatus && readsetStatus.new !== undefined
            ) {
                finalNewReleaseStates[key] = readsetStatus.new
            }
        }
        await dispatch(api.datasets.setReleaseStatus(datasetID, finalNewReleaseStates)).then(
            () => {
                const id = "SET_RELEASE_STATUS_SUCCESS"
                dispatch(notifySuccess({
                    id,
                    title: "Successfully updated release statuses",
                    duration: 5
                }))
            },
            (error) => {
                const id = "SET_RELEASE_STATUS_ERROR"
                dispatch(notifyError({
                    id,
                    title: "Failed to update release statuses",
                    description: error.data,
                    duration: INFINITE_DURATION,
                }))
            }
        )
        // await dispatch(ReadsetTableActions.refreshPage()) // already updated implicitly by refreshDataset
        for (const key in finalNewReleaseStates) {
            setReadsetReleaseStates(produce((readsetReleaseStates) => {
                readsetReleaseStates[key] = {
                    old: finalNewReleaseStates[key],
                    new: undefined
                }
            }))
        }
    }, [datasetID, dispatch, readsetReleaseStates])

    return useMemo(() => ({
        readsetReleaseStates,
        setAllReleaseStatus,
        toggleReleaseStatus,
        undoChanges,
        updateReleaseStatus,
    }), [readsetReleaseStates, setAllReleaseStatus, toggleReleaseStatus, undoChanges, updateReleaseStatus])
}

function useColumns(filters: FilterSet, readsetTableCallbacks: PagedItemsActionsCallbacks, renderReleaseStatus: (value: any, record: ObjectWithReadset, index: number) => React.JSX.Element) {
    const columnDefinitions = useReadsetColumnDefinitions({
        renderReleaseStatus
    })

    let readsetTableColumns = [
        columnDefinitions.ID,
        columnDefinitions.SAMPLE_NAME,
        columnDefinitions.RELEASE_STATUS,
        columnDefinitions.LIBRARY_TYPE,
        columnDefinitions.INDEX,
        columnDefinitions.NUMBER_READS,
    ]
    readsetTableColumns = setColumnWidths(
        readsetTableColumns,
        {
            [ReadsetColumnID.ID]: 125,
            [ReadsetColumnID.SAMPLE_NAME]: 125,
            [ReadsetColumnID.RELEASE_STATUS]: 125,
            [ReadsetColumnID.LIBRARY_TYPE]: 125,
            [ReadsetColumnID.INDEX]: 125,
            [ReadsetColumnID.NUMBER_READS]: 125,
        }

    )
    const columns = useFilteredColumns(
        readsetTableColumns,
        READSET_COLUMN_FILTERS,
        READSET_FILTER_KEYS,
        filters,
        readsetTableCallbacks.setFilterCallback,
        readsetTableCallbacks.setFilterOptionsCallback
    )

    return columns
}


interface ReleaseStatusButtonProps {
    readsetStatus: NonNullable<ReleaseStatusManagerState[Readset["id"]]>
    disabled: boolean
    onClick: React.MouseEventHandler<HTMLElement>
}
function ReleaseStatusButton({ readsetStatus, disabled, onClick }: ReleaseStatusButtonProps) {
    return <Button
            disabled={disabled}
            style={{
                color: readsetStatus.new !== undefined
                    ? NEW_RELEASE_STATUS_COLOR[readsetStatus.new]
                    : "grey",
                width: "6em",
                fontWeight: "bold"
            }}
            onClick={onClick}
            >
                {RELEASE_STATUS_STRING[getCurrentReleaseStatus(readsetStatus)]}
        </Button>
}

function wrapReadset(readset: Readset): ObjectWithReadset {
    return { readset }
}
