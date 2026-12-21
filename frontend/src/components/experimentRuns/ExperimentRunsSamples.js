import React from "react"
import { connect } from "react-redux"

import { Typography, Listy, Empty } from "antd"
import { withSample } from "../../utils/withItem"
import { Link } from "react-router-dom"
import { CheckCircleTwoTone, CloseCircleTwoTone } from "@ant-design/icons"
const { Text, Title } = Typography

import { list as listProcessMeasurements } from "../../modules/processMeasurements/actions"

const renderSample = (sample, sampleKind) => {
  return (
    <>
      <Link to={`/samples/${sample.id}`}>
        {sample.depleted ? (
          <CloseCircleTwoTone twoToneColor="#eb2f96" />
        ) : (
          <CheckCircleTwoTone twoToneColor="#52c41a" />
        )}{" "}
        <b>{sample.name}</b> sample ({sampleKind}) {sample.coordinates && `@ ${sample.coordinates}`}
      </Link>
    </>
  )
}

const renderProcessMeasurement = (processMeasurement) => (
  <React.Fragment key={processMeasurement.id}>{
    processMeasurement.volume_used} µL
  </React.Fragment>
)

const renderListHeader = (container) => {
  return (
    <>
      <Title level={5}>
        Samples inside container <Link to={`/containers/${container.id}`}> {container.name} </Link>
      </Title>
      <Title level={5} style={{ textAlign: "right" }}>
        Volume used
      </Title>
    </>
  )
}

const mapStateToProps = (state) => ({
  samplesByID: state.samples.itemsByID,
  sampleKindsByID: state.sampleKinds.itemsByID,
  processMeasurementsByID: state.processMeasurements.itemsByID,
})

const actionCreators = { listProcessMeasurements }

const ExperimentRunsSamples = ({
  container,
  experimentRun,
  samplesByID,
  sampleKindsByID,
  processMeasurementsByID,
  listProcessMeasurements,
}) => {
  const samplesData = container ? container.samples : undefined

  const isProcessMeasurementsLoaded =
    experimentRun &&
    Object.values(processMeasurementsByID).some((pm) => pm.process == experimentRun.process)

  if (experimentRun && !isProcessMeasurementsLoaded)
    listProcessMeasurements({ process: experimentRun.process })

  const processMeasurements = isProcessMeasurementsLoaded
    ? Object.values(processMeasurementsByID).filter((pm) => pm.process == experimentRun.process)
    : undefined

  const renderPMsForSampleID = (sampleID) => {
    if (isProcessMeasurementsLoaded && sampleID && processMeasurements) {
      return processMeasurements
        .filter((pm) => pm.child_sample == sampleID)
        .map((pm) => renderProcessMeasurement(pm))
    } else return []
  }

  return (
    <>
      <div style={{ paddingBlock: 12 }}>{renderListHeader(container)}</div>
      {samplesData?.length > 0 ? (
        <Listy
          items={samplesData}
          rowKey={(sampleId) => sampleId}
          styles={{
            item: {
              padding: "12px 0",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
            },
          }}
          itemRender={(sampleId) => {
            const id = withSample(samplesByID, sampleId, (sample) => sample.id, "Loading...")
            const sample = samplesByID[id]
            return (
              <>
                <div>
                  {sample ? (
                    renderSample(sample, sampleKindsByID[sample.sample_kind]?.name)
                  ) : (
                    <>
                      <Link to={`/samples/${sampleId}`}> Sample </Link>{" "}
                      <Text type="secondary">loading...</Text>
                    </>
                  )}
                </div>
                <div>{renderPMsForSampleID(sampleId)}</div>
              </>
            )
          }}
        />
      ) : (
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} />
      )}
    </>
  )
}

export default connect(mapStateToProps, actionCreators)(ExperimentRunsSamples)
