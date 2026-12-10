import React, { useEffect } from "react";
import {connect} from "react-redux";

import {Listy,Empty,Spin} from "antd";
import {Link} from "react-router-dom";
import {list as listExperimentRuns} from "../../modules/experimentRuns/actions";
import { useAppDispatch } from "../../hooks";


const mapStateToProps = state => ({
  experimentRunsByID: state.experimentRuns.itemsByID,
  runTypesByID: state.runTypes.itemsByID,
  instrumentsByID: state.instruments.itemsByID,
});

const actionCreators = {};

const ExperimentRunsListSection = ({
  experimentRunsIDs,
  experimentRunsByID,
  runTypesByID,
  instrumentsByID,
}) => {
  const dispatch = useAppDispatch()

  const hasExperimentRuns = experimentRunsIDs.length
  const experimentRunsLoaded = hasExperimentRuns && experimentRunsByID[experimentRunsIDs[0]]
  const experimentRunsReady = experimentRunsIDs && (!hasExperimentRuns|| experimentRunsLoaded)
  let experimentRuns = []

  useEffect(() => {
    if (hasExperimentRuns && !experimentRunsLoaded)
      dispatch(listExperimentRuns({id__in: experimentRunsIDs.join()}))
  }, [dispatch, experimentRunsIDs, experimentRunsLoaded, hasExperimentRuns])

  if (experimentRunsLoaded)
    experimentRuns = experimentRunsIDs?.map(erID => experimentRunsByID[erID])

  return (
    <>
        <Spin spinning={!experimentRunsReady}>
            {experimentRuns.length > 0 ? (
              <Listy
                rowKey="id"
                items={experimentRuns}
                styles={{ item: { padding: "12px 24px" } }}

                itemRender={experimentRun => (
                  <>
                    {`${experimentRun.start_date}  -  `}
                    <Link to={`/experiment-runs/${experimentRun.id}`}>
                       {`[Experiment #${experimentRun.id}]  `}
                    </Link>
                    {runTypesByID[experimentRun.run_type]?.name}
                    {` (${instrumentsByID[experimentRun.instrument]?.name})`}
                  </>
                )}
              />):!experimentRunsReady ? (
                   <div style={{ minHeight: 53 }} />
                ) : ( <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} />
  )}
</Spin>
    </>
  );
};

export default connect(mapStateToProps, actionCreators)(ExperimentRunsListSection);
