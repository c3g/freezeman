import React, { useCallback, useEffect, useMemo, useState } from "react"
import { useAppSelector } from "../../hooks"
import { selectDatasetsByID, selectDatasetsTable } from "../../selectors"
import DatasetsTableActions from '../../modules/datasetsTable/actions'
import { usePagedItemsActionsCallbacks } from "../pagedItemsTable/usePagedItemsActionCallbacks"
import FiltersBar from "../filters/filtersBar/FiltersBar"
import PagedItemsTable, { PagedItemsTableProps, PagedItemTableSelection } from "../pagedItemsTable/PagedItemsTable"
import { DATASET_COLUMN_DEFINITIONS, DATASET_FILTER_DEFINITIONS, DATASET_FILTER_KEYS, DatasetColumnID, ObjectWithDataset } from "./DatasetsTableColumns"
import { useFilteredColumns } from "../pagedItemsTable/useFilteredColumns"
import { useItemsByIDToDataObjects } from "../pagedItemsTable/useItemsByIDToDataObjects"
import useExpandableTableDatasetComments from "./ExpandableTableDatasetComments"
import { ExperimentRun, Project } from "../../models/frontend_models"
import DatasetBatchReleaseButtons from "./DatasetBatchReleaseButtons"

export interface DatasetTableProps {
	run_id?: ExperimentRun['id']
	project_id?: Project['id']
	/** Show a selection column and the batch release buttons. */
	selectable?: boolean
	scroll?: NonNullable<PagedItemsTableProps<ObjectWithDataset>['scroll']>
}
function DatasetTable({ run_id, project_id, selectable, scroll }: DatasetTableProps) {

	const pagedItems = useAppSelector(selectDatasetsTable)
	const { filters } = pagedItems

	const callbacks = usePagedItemsActionsCallbacks(DatasetsTableActions)
	useEffect(() => {
		if (run_id) {
			callbacks.setFixedFilterCallback({
				value: run_id.toString(),
				description: {
					...DATASET_FILTER_DEFINITIONS[DatasetColumnID.RUN_ID],
					key: DATASET_FILTER_KEYS[DatasetColumnID.RUN_ID]
				}
			})
		} else if (project_id) {
			callbacks.setFixedFilterCallback({
				value: project_id.toString(),
				description: {
					...DATASET_FILTER_DEFINITIONS[DatasetColumnID.PROJECT_ID],
					key: DATASET_FILTER_KEYS[DatasetColumnID.PROJECT_ID]
				}
			})
		} else {
			callbacks.setFixedFilterCallback({ value: undefined })
		}
		callbacks.refreshPageCallback()
	}, [callbacks, run_id, project_id])

	// avoid showing stale data initially in another page
	useEffect(() => {
		return () => {
			callbacks.resetPagedItemsCallback()
		}
	}, [callbacks])

	const tableColumns = useMemo(() => {
		const columns = [
			DATASET_COLUMN_DEFINITIONS.ID,
			...(run_id ? [] : [DATASET_COLUMN_DEFINITIONS.RUN]),
			...(project_id ? [] : [DATASET_COLUMN_DEFINITIONS.PROJECT]),
			DATASET_COLUMN_DEFINITIONS.LANE,
			DATASET_COLUMN_DEFINITIONS.VALIDATION_STATUS,
			DATASET_COLUMN_DEFINITIONS.LATEST_VALIDATION_UPDATE,
			DATASET_COLUMN_DEFINITIONS.READSETS_RELEASED,
			DATASET_COLUMN_DEFINITIONS.LATEST_RELEASE_UPDATE,
		]
		return columns
	}, [run_id, project_id])

  	const tweakedColumns = useFilteredColumns(
          tableColumns,
          DATASET_FILTER_DEFINITIONS,
          DATASET_FILTER_KEYS,
          filters,
          callbacks.setFilterCallback,
          callbacks.setFilterOptionsCallback
	)

	const expandable = useExpandableTableDatasetComments()

	const getDataObjectsByID = useItemsByIDToDataObjects(selectDatasetsByID, dataset => {return {dataset}})

	const [defaultSelection, setDefaultSelection] = useState(false)
	const [exceptedItems, setExceptedItems] = useState<React.Key[]>([])
	// Changing the key of the table remounts it, which clears its internal selection.
	const [selectionResetKey, setSelectionResetKey] = useState(0)
	const selectedCount = defaultSelection ? pagedItems.totalCount - exceptedItems.length : exceptedItems.length

	// The table clears its selection when the filters change and reports it through this callback.
	const selection: PagedItemTableSelection | undefined = useMemo(() => selectable ? {
		onSelectionChanged: (items, selectAll) => {
			setExceptedItems(items)
			setDefaultSelection(selectAll)
		}
	} : undefined, [selectable])

	const allFilters = useMemo(() => ({ ...pagedItems.fixedFilters, ...filters }), [pagedItems.fixedFilters, filters])

	const handleBatchDone = useCallback(() => {
		setDefaultSelection(false)
		setExceptedItems([])
		setSelectionResetKey(key => key + 1)
		callbacks.refreshPageCallback()
	}, [callbacks])

		return(
			<>
                <FiltersBar filters={filters} clearFilters={callbacks.clearFiltersCallback}/>
				{selectable && (
					<DatasetBatchReleaseButtons
						defaultSelection={defaultSelection}
						exceptedItems={exceptedItems}
						selectedCount={selectedCount}
						filters={allFilters}
						onDone={handleBatchDone}
					/>
				)}
                <PagedItemsTable<ObjectWithDataset>
                    key={selectionResetKey}
                    selection={selection}
                    columns={tweakedColumns}
                    expandable={expandable}
                    getDataObjectsByID={getDataObjectsByID}
                    pagedItems={pagedItems}
                    usingFilters={false}
                    {...callbacks}
					scroll={scroll}
					initialLoad={false}
                />
		</>
	)
}

export default DatasetTable
