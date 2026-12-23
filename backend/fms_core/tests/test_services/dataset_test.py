import json
import os
import tempfile
from unittest import mock

from django.test import TestCase
from django.utils import timezone
from django.contrib.auth.models import User

from fms_core.services.project import create_full_project
from fms_core.services.dataset import (create_dataset,
                                       create_dataset_file,
                                       reset_dataset_content,
                                       set_experiment_run_lane_validation_status,
                                       get_experiment_run_lane_validation_status,
                                       set_all_readsets_release_status,
                                       set_datasets_release_status,
                                       get_dataset_root_folder)
from fms_core.models._constants import ReleaseStatus, ValidationStatus, INDEX_READ_FORWARD, INDEX_READ_REVERSE
from fms_core.models import (
    RunType,
    Container,
    Instrument,
    Platform,
    InstrumentType,
    Process,
    Protocol,
    ExperimentRun,
    Project,
    ParentProject,
    Dataset,
    DatasetFile,
    Readset,
    Metric
)
from fms_core.tests.constants import create_container

class DatasetServicesTestCase(TestCase):
    def setUp(self) -> None:
        self.METRIC_REPORT_URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
        self.currentuser = User.objects.get(username="biobankadmin")

        self.start_date = "2025-04-07"
        self.experiment_name = "test_run"
        self.run_type_name = "Illumina"
        self.run_type, _ = RunType.objects.get_or_create(name=self.run_type_name)

        self.container, _ = Container.objects.get_or_create(**create_container(name="Flowcell1212testtest", barcode="Flowcell1212testtest", kind="illumina-novaseq-s4 flowcell"))
        self.container_invalid_kind, _ = Container.objects.get_or_create(**create_container(name="NotAFlowcell", barcode="NotAFlowcell", kind="96-well plate"))

        platform, _ = Platform.objects.get_or_create(name="PlatformTest")
        instrument_type, _ = InstrumentType.objects.get_or_create(type="InstrumentTypeTest",
                                                                  platform=platform,
                                                                  index_read_5_prime=INDEX_READ_FORWARD,
                                                                  index_read_3_prime=INDEX_READ_REVERSE)
        self.instrument_name = "Instrument1"
        self.instrument, _ = Instrument.objects.get_or_create(name=self.instrument_name,
                                                              type=instrument_type,
                                                              serial_id="Test101")

        self.protocol_name = "MyProtocolTest"
        self.protocol, _ = Protocol.objects.get_or_create(name=self.protocol_name)
        self.process = Process.objects.create(protocol=self.protocol, comment="Process test for ExperimentRun")

        self.project, _, _ = create_full_project(name="MY_NAME_IS_PROJECT", external_id="P031553", external_name="ClientProject")
        self.project_without_external = Project.objects.create(name="MY_PROJECT_NO_EXTERNAL")

        self.experiment_run = ExperimentRun.objects.create(name=self.experiment_name,
                                                           run_type=self.run_type,
                                                           container=self.container,
                                                           instrument=self.instrument,
                                                           process=self.process,
                                                           start_date=self.start_date)

    def test_create_dataset(self):
        dataset, errors, warnings = create_dataset(project_id=self.project.id,
                                                   experiment_run_id=self.experiment_run.id,
                                                   lane=1,
                                                   user_obj=self.currentuser,
                                                   metric_report_url=self.METRIC_REPORT_URL)
        self.assertFalse(errors, "errors occured while creating a valid dataset with create_dataset")
        self.assertFalse(warnings, "warnings is expected to be empty")
        self.assertIsNotNone(dataset)

        self.assertEqual(Dataset.objects.count(), 1)
        self.assertEqual(dataset.project.parent_project.external_id, "P031553")
        self.assertEqual(dataset.experiment_run.name, "test_run")
        self.assertEqual(dataset.lane, 1)
        self.assertEqual(dataset.metric_report_url, self.METRIC_REPORT_URL)
        self.assertEqual(dataset.project.name, self.project.name)
    
    def test_create_dataset_without_metric_report(self):
        dataset, errors, warnings = create_dataset(project_id=self.project.id,
                                                   experiment_run_id=self.experiment_run.id,
                                                   lane=1,
                                                   user_obj=self.currentuser)
        self.assertFalse(errors, "errors occured while creating a valid dataset with create_dataset")
        self.assertFalse(warnings, "warnings is expected to be empty")
        self.assertIsNotNone(dataset)

        self.assertEqual(Dataset.objects.count(), 1)
        self.assertEqual(dataset.project.parent_project.external_id, "P031553")
        self.assertEqual(dataset.experiment_run.name, "test_run")
        self.assertEqual(dataset.lane, 1)
        self.assertEqual(dataset.project.name, self.project.name)
        self.assertIsNone(dataset.metric_report_url)

    def test_create_dataset_without_replace(self):
        dataset, errors, warnings = create_dataset(project_id=self.project.id,
                                                   experiment_run_id=self.experiment_run.id,
                                                   lane=1,
                                                   user_obj=self.currentuser)
        _, errors, _ = create_dataset(project_id=self.project.id,
                                      experiment_run_id=self.experiment_run.id,
                                      lane=1,
                                      user_obj=self.currentuser)
        self.assertTrue(errors)
    
    def test_create_dataset_with_replace(self):
        dataset, errors, warnings = create_dataset(project_id=self.project.id,
                                                   experiment_run_id=self.experiment_run.id,
                                                   lane=1,
                                                   user_obj=self.currentuser)
        readset = Readset.objects.create(name="My_Readset", sample_name="My", dataset=dataset)
        dataset_file, errors, warnings = create_dataset_file(readset, file_path="file_path", size=3)

        dataset, errors, warnings = create_dataset(project_id=self.project.id,
                                                   experiment_run_id=self.experiment_run.id,
                                                   lane=1,
                                                   user_obj=self.currentuser,
                                                   metric_report_url=self.METRIC_REPORT_URL,
                                                   replace=True)
        self.assertIsNotNone(dataset)
        self.assertCountEqual(errors, [])
        if dataset:
            self.assertCountEqual(Readset.objects.filter(dataset=dataset.id), [])
            self.assertCountEqual(DatasetFile.objects.filter(readset=readset.id), [])
            self.assertEqual(dataset.metric_report_url, self.METRIC_REPORT_URL)

    def test_reset_dataset_content(self):
        dataset, _, _ = create_dataset(project_id=self.project.id,
                                       experiment_run_id=self.experiment_run.id,
                                       lane=1,
                                       user_obj=self.currentuser,
                                       metric_report_url=self.METRIC_REPORT_URL)
        readset = Readset.objects.create(name="My_Readset",
                                         sample_name="My",
                                         dataset=dataset,
                                         release_status=ReleaseStatus.BLOCKED,
                                         release_status_timestamp=timezone.now(),
                                         released_by=self.currentuser)
        dataset_file, errors, warnings = create_dataset_file(readset=readset, file_path="file_path", size=3)
        metric = Metric.objects.create(readset=readset, name="Reads", metric_group="RunQC", value_numeric=1000)

        self.assertEqual(Dataset.objects.count(), 1)
        self.assertEqual(DatasetFile.objects.count(), 1)
        self.assertEqual(Readset.objects.count(), 1)
        self.assertEqual(Metric.objects.count(), 1)

        errors, warnings = reset_dataset_content(dataset=dataset, user_obj=self.currentuser)
        
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])
        self.assertEqual(Dataset.objects.count(), 1)
        self.assertEqual(DatasetFile.objects.count(), 0)
        self.assertEqual(Readset.objects.count(), 0)
        self.assertEqual(Metric.objects.count(), 0)
        

    def test_create_dataset_file(self):
        dataset, errors, warnings = create_dataset(project_id=self.project.id,
                                                   experiment_run_id=self.experiment_run.id,
                                                   lane=1,
                                                   user_obj=self.currentuser)
        readset = Readset.objects.create(name="My_Readset",
                                         sample_name="My",
                                         dataset=dataset,
                                         release_status=ReleaseStatus.BLOCKED,
                                         release_status_timestamp=timezone.now(),
                                         released_by=self.currentuser)
        dataset_file, errors, warnings = create_dataset_file(readset=readset, file_path="file_path", size=3)

        self.assertCountEqual(errors, [])
        self.assertCountEqual(warnings, [])
        self.assertIsNotNone(dataset_file)

        self.assertEqual(DatasetFile.objects.count(), 1)
        self.assertEqual(dataset_file.readset, readset)
        self.assertEqual(dataset_file.file_path, "file_path")
        self.assertEqual(dataset_file.readset.validation_status, ValidationStatus.AVAILABLE)
        self.assertIsNone(dataset_file.readset.validation_status_timestamp)

    def test_create_dataset_file_with_validation_status_passed(self):
        dataset, errors, warnings = create_dataset(project_id=self.project.id,
                                                   experiment_run_id=self.experiment_run.id,
                                                   lane=1,
                                                   user_obj=self.currentuser)
        readset = Readset.objects.create(name="My_Readset",
                                         sample_name="My",
                                         dataset=dataset,
                                         validation_status=ValidationStatus.PASSED,
                                         validation_status_timestamp=timezone.now(),
                                         validated_by=self.currentuser)
        dataset_file, errors, warnings = create_dataset_file(readset=readset, file_path="file_path", size=3)

        self.assertFalse(errors, "errors occured while creating a valid dataset file with create_dataset_file")
        self.assertFalse(warnings, "warnings is expected to be empty")
        self.assertIsNotNone(dataset_file)
        self.assertEqual(dataset_file.readset.release_status, ReleaseStatus.AVAILABLE)
        self.assertIsNone(dataset_file.readset.release_status_timestamp)
        self.assertIsNone(dataset_file.readset.released_by)
        self.assertEqual(dataset_file.readset.validation_status, ValidationStatus.PASSED)
        self.assertIsNotNone(dataset_file.readset.validation_status_timestamp)
        self.assertEqual(dataset_file.readset.validated_by, self.currentuser)

    def test_set_experiment_run_lane_validation_status(self):
        dataset, _, _ = create_dataset(project_id=self.project.id,
                                       experiment_run_id=self.experiment_run.id,
                                       lane=1,
                                       user_obj=self.currentuser)
        readset = Readset.objects.create(name="My_Readset", sample_name="My", dataset=dataset)
        dataset_file, _, _ = create_dataset_file(readset=readset, file_path="file_path", size=3)

        count, errors, warnings = set_experiment_run_lane_validation_status(experiment_run_id=self.experiment_run.id, lane=dataset.lane, validation_status=ValidationStatus.FAILED, validated_by=self.currentuser)

        dataset_file.refresh_from_db()

        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])
        self.assertEqual(count, 1)
        self.assertEqual(dataset_file.readset.validation_status, ValidationStatus.FAILED)
        self.assertIsNotNone(dataset_file.readset.validation_status_timestamp)
        self.assertEqual(dataset_file.readset.validated_by, self.currentuser)

    def test_set_experiment_run_lane_validation_status_missing_external_project_id(self):
        dataset, _, _ = create_dataset(project_id=self.project_without_external.pk,
                                       experiment_run_id=self.experiment_run.pk,
                                       lane=1,
                                       user_obj=self.currentuser)
        assert dataset is not None

        Readset.objects.create(name="My_Readset", sample_name="My", dataset=dataset)

        count, errors, warnings = set_experiment_run_lane_validation_status(
            experiment_run_id=self.experiment_run.pk,
            lane=dataset.lane,
            validation_status=ValidationStatus.PASSED,
            validated_by=self.currentuser
        )

        self.assertEqual(count, 0)
        self.assertTrue(errors)
        self.assertIn("missing an external project id", errors[0])
        self.assertEqual(warnings, [])

    def test_set_datasets_release_status_missing_external_project_id(self):
        dataset, _, _ = create_dataset(project_id=self.project_without_external.pk,
                                       experiment_run_id=self.experiment_run.pk,
                                       lane=1,
                                       user_obj=self.currentuser)
        assert dataset is not None

        readset = Readset.objects.create(name="My_Readset", sample_name="My", dataset=dataset)

        counts, errors, warnings = set_datasets_release_status({dataset.pk: {readset.pk: ReleaseStatus.RELEASED}}, self.currentuser)

        self.assertIsNone(counts)
        self.assertTrue(errors)
        self.assertIn("missing an external project id", errors[0])
        self.assertEqual(warnings, [])

    def test_get_experiment_run_lane_validation_status(self):
        dataset, _, _ = create_dataset(project_id=self.project.id,
                                       experiment_run_id=self.experiment_run.id,
                                       lane=1,
                                       user_obj=self.currentuser)
        readset = Readset.objects.create(name="My_Readset", sample_name="My", dataset=dataset)
        dataset_file, _, _ = create_dataset_file(readset=readset, file_path="file_path", size=3)

        validation_status, errors, warnings = get_experiment_run_lane_validation_status(experiment_run_id=self.experiment_run.id, lane=dataset.lane)

        dataset_file.refresh_from_db()

        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])
        self.assertEqual(validation_status, ValidationStatus.AVAILABLE)
        self.assertEqual(dataset_file.readset.validation_status, ValidationStatus.AVAILABLE)
        self.assertIsNone(dataset_file.readset.validation_status_timestamp)

        count, errors, warnings = set_experiment_run_lane_validation_status(experiment_run_id=self.experiment_run.id, lane=dataset.lane, validation_status=ValidationStatus.FAILED, validated_by=self.currentuser)

        validation_status, errors, warnings = get_experiment_run_lane_validation_status(experiment_run_id=self.experiment_run.id, lane=dataset.lane)

        dataset_file.refresh_from_db()

        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])
        self.assertEqual(validation_status, ValidationStatus.FAILED)
        self.assertEqual(dataset_file.readset.validation_status, ValidationStatus.FAILED)
        self.assertIsNotNone(dataset_file.readset.validation_status_timestamp)
        self.assertEqual(dataset_file.readset.validated_by, self.currentuser)

    def test_get_dataset_root_folder(self):
        ROOT_FOLDER_PATH_1 = "/lb/robot/research/freezeman-processing/novaseq/2023/230913_A01861_0132_AHJMNCDSX7_AlaskaRun02-novaseq/Unaligned.1/Project_24"
        ROOT_FOLDER_PATH_2 = "/lb/robot/research/freezeman-processing/novaseq/2023/230913_A01861_0132_AHJMNCDSX7_AlaskaRun02-novaseq/Unaligned.1"
        ROOT_FOLDER_PATH_3 = None
        TEST_READSETS_1 = [("readset_1", [("/lb/robot/research/freezeman-processing/novaseq/2023/230913_A01861_0132_AHJMNCDSX7_AlaskaRun02-novaseq/Unaligned.1/Project_24/Sample_FG_GL_19T_443_639936/FG_GL_19T_443_639936_S1_L001_R1_001.fastq.gz", 12),
                                          ("/lb/robot/research/freezeman-processing/novaseq/2023/230913_A01861_0132_AHJMNCDSX7_AlaskaRun02-novaseq/Unaligned.1/Project_24/Sample_FG_GL_19T_443_639936/FG_GL_19T_443_639936_S1_L001_R2_001.fastq.gz", 1611)]),
                           ("readset_3", [("/lb/robot/research/freezeman-processing/novaseq/2023/230913_A01861_0132_AHJMNCDSX7_AlaskaRun02-novaseq/Unaligned.1/Project_24/Sample_WB_LL_19T_257_639937/WB_LL_19T_257_639937_S2_L001_R1_001.fastq.gz", 2451),
                                          ("/lb/robot/research/freezeman-processing/novaseq/2023/230913_A01861_0132_AHJMNCDSX7_AlaskaRun02-novaseq/Unaligned.1/Project_24/Sample_WB_LL_19T_257_639937/WB_LL_19T_257_639937_S2_L001_R2_001.fastq.gz", 41111)]),
                           ("readset_5", [("/lb/robot/research/freezeman-processing/novaseq/2023/230913_A01861_0132_AHJMNCDSX7_AlaskaRun02-novaseq/Unaligned.1/Project_24/Sample_SR_CL_19T_174_639942/SR_CL_19T_174_639942_S7_L001_R1_001.fastq.gz", 3144)])]
        dataset_obj, _, _ = create_dataset(project_id=self.project.id,
                                           experiment_run_id=self.experiment_run.id,
                                           lane=1,
                                           user_obj=self.currentuser)

        for readset_name, files_info in TEST_READSETS_1:
            readset_obj = Readset.objects.create(name=readset_name, sample_name=readset_name, dataset=dataset_obj)
            for file_info in files_info:
                file_path, size = file_info
                create_dataset_file(readset=readset_obj, file_path=file_path, size=size)

        root_folder_path, errors, warnings = get_dataset_root_folder(dataset_obj.id)

        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])
        self.assertEqual(root_folder_path, ROOT_FOLDER_PATH_1)

        TEST_READSETS_2 = [("readset_2", [("/lb/robot/research/freezeman-processing/novaseq/2023/230913_A01861_0132_AHJMNCDSX7_AlaskaRun02-novaseq/Unaligned.1/Project_25/Sample_FG_GL_19T_443_639936/FG_GL_19T_443_639936_S1_L001_R1_001.fastq.gz", 12),
                                          ("/lb/robot/research/freezeman-processing/novaseq/2023/230913_A01861_0132_AHJMNCDSX7_AlaskaRun02-novaseq/Unaligned.1/Project_25/Sample_FG_GL_19T_443_639936/FG_GL_19T_443_639936_S1_L001_R2_001.fastq.gz", 1611)])]

        for readset_name, files_info in TEST_READSETS_2:
            readset_obj = Readset.objects.create(name=readset_name, sample_name=readset_name, dataset=dataset_obj)
            for file_info in files_info:
                file_path, size = file_info
                create_dataset_file(readset=readset_obj, file_path=file_path, size=size)

        root_folder_path, errors, warnings = get_dataset_root_folder(dataset_obj.id)

        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])
        self.assertEqual(root_folder_path, ROOT_FOLDER_PATH_2)

        TEST_READSETS_3 = [("readset_4", [("test/nb/robot/research/freezeman-processing/novaseq/2023/230913_A01861_0132_AHJMNCDSX7_AlaskaRun02-novaseq/Unaligned.1/Project_24/Sample_WB_LL_19T_257_639937/WB_LL_19T_257_639937_S2_L001_R1_001.fastq.gz", 2451),
                                          ("test/nb/robot/research/freezeman-processing/novaseq/2023/230913_A01861_0132_AHJMNCDSX7_AlaskaRun02-novaseq/Unaligned.1/Project_24/Sample_WB_LL_19T_257_639937/WB_LL_19T_257_639937_S2_L001_R2_001.fastq.gz", 41111)])]

        for readset_name, files_info in TEST_READSETS_3:
            readset_obj = Readset.objects.create(name=readset_name, sample_name=readset_name, dataset=dataset_obj)
            for file_info in files_info:
                file_path, size = file_info
                create_dataset_file(readset=readset_obj, file_path=file_path, size=size)

        root_folder_path, errors, warnings = get_dataset_root_folder(dataset_obj.id)

        self.assertEqual(errors, ["Could not find a common path. Error: Can't mix absolute and relative paths."])
        self.assertEqual(warnings, [])
        self.assertEqual(root_folder_path, ROOT_FOLDER_PATH_3)

    # Batched release of datasets

    def _use_trigger_folders(self):
        """Redirect the validation and release trigger files to temporary folders for the test."""
        validated_dir = tempfile.TemporaryDirectory()
        released_dir = tempfile.TemporaryDirectory()
        self.addCleanup(validated_dir.cleanup)
        self.addCleanup(released_dir.cleanup)
        for target, folder in (("fms_core.services.dataset.VALIDATED_FILES_OUTPUT_PATH", validated_dir.name),
                               ("fms_core.services.dataset.RELEASED_FILES_OUTPUT_PATH", released_dir.name)):
            patcher = mock.patch(target, folder)
            patcher.start()
            self.addCleanup(patcher.stop)
        return validated_dir.name, released_dir.name

    def _make_dataset(self, project: Project, lane: int, validation_status=ValidationStatus.PASSED, file_count: int = 2, readset_count: int = 1):
        """Make a dataset of the test run with readset_count readsets that have file_count files each."""
        dataset, _, _ = create_dataset(project_id=project.id,
                                       experiment_run_id=self.experiment_run.id,
                                       lane=lane,
                                       user_obj=self.currentuser)
        assert dataset is not None
        # Readset.clean() requires a timestamp and a user for any status other than AVAILABLE, and forbids them for AVAILABLE.
        validated = validation_status != ValidationStatus.AVAILABLE
        for readset_index in range(readset_count):
            readset = Readset.objects.create(name=f"Readset_{project.id}_{lane}_{readset_index}",
                                             sample_name="My",
                                             dataset=dataset,
                                             validation_status=validation_status,
                                             validation_status_timestamp=timezone.now() if validated else None,
                                             validated_by=self.currentuser if validated else None)
            for index in range(file_count):
                create_dataset_file(readset=readset, file_path=f"/path/{project.id}_{lane}_{readset_index}_{index}.fastq.gz", size=3)
        return dataset

    def _read_trigger_files(self, folder: str) -> list[dict]:
        return [json.load(open(os.path.join(folder, name))) for name in sorted(os.listdir(folder)) if name.endswith(".json")]

    def test_set_datasets_release_status_same_project_one_file(self):
        _, released_dir = self._use_trigger_folders()
        dataset_1 = self._make_dataset(self.project, lane=1)
        dataset_2 = self._make_dataset(self.project, lane=2)

        counts, errors, warnings = set_all_readsets_release_status([dataset_1.id, dataset_2.id], ReleaseStatus.RELEASED, self.currentuser)

        self.assertEqual(errors, [])
        self.assertEqual(counts, {dataset_1.id: 1, dataset_2.id: 1})
        files = self._read_trigger_files(released_dir)
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0]["data_release_action"], "released")
        self.assertEqual(files[0]["external_project_id"], "P031553")
        self.assertNotIn("project_names", files[0])
        self.assertTrue(all(entry["project_name"] == "MY_NAME_IS_PROJECT" for entry in files[0]["datasets"]))
        self.assertEqual(sorted(entry["dataset_id"] for entry in files[0]["datasets"]), sorted([dataset_1.id, dataset_2.id]))
        self.assertTrue(all(len(entry["files"]) == 2 for entry in files[0]["datasets"]))
        self.assertTrue(Readset.objects.filter(dataset__in=[dataset_1, dataset_2], release_status=ReleaseStatus.RELEASED, released_by=self.currentuser).count() == 2)

    def test_set_datasets_release_status_two_hercules_projects_two_files(self):
        _, released_dir = self._use_trigger_folders()
        # P000000 to P000004 are seeded by migration 0082. A seeded id makes the parent project creation fail.
        other_project, project_errors, _ = create_full_project(name="OTHER_PROJECT", external_id="P031554", external_name="OtherClient")
        self.assertEqual(project_errors, [])
        dataset_1 = self._make_dataset(self.project, lane=1)
        dataset_2 = self._make_dataset(other_project, lane=2)

        _, errors, _ = set_all_readsets_release_status([dataset_1.id, dataset_2.id], ReleaseStatus.RELEASED, self.currentuser)

        self.assertEqual(errors, [])
        files = self._read_trigger_files(released_dir)
        self.assertEqual(sorted(file["external_project_id"] for file in files), ["P031553", "P031554"])
        self.assertTrue(all(len(file["datasets"]) == 1 for file in files))

    def test_set_datasets_release_status_two_freezeman_projects_one_file(self):
        _, released_dir = self._use_trigger_folders()
        sibling_project = Project.objects.create(name="MY_SIBLING_PROJECT", parent_project=self.project.parent_project)
        dataset_1 = self._make_dataset(self.project, lane=1)
        dataset_2 = self._make_dataset(sibling_project, lane=2)

        _, errors, _ = set_all_readsets_release_status([dataset_1.id, dataset_2.id], ReleaseStatus.RELEASED, self.currentuser)

        self.assertEqual(errors, [])
        files = self._read_trigger_files(released_dir)
        self.assertEqual(len(files), 1)
        self.assertNotIn("project_names", files[0])
        project_name_by_dataset = {entry["dataset_id"]: entry["project_name"] for entry in files[0]["datasets"]}
        self.assertEqual(project_name_by_dataset, {dataset_1.id: "MY_NAME_IS_PROJECT", dataset_2.id: "MY_SIBLING_PROJECT"})

    def test_release_files_of_same_project_in_same_second_have_different_names(self):
        _, released_dir = self._use_trigger_folders()
        dataset_1 = self._make_dataset(self.project, lane=1)
        dataset_2 = self._make_dataset(self.project, lane=2)

        fixed_name = ("released_P031553_2026-01-01_00-00-00.json", "2026-01-01T00:00:00")
        with mock.patch("fms_core.services.dataset.make_timestamped_filename", return_value=fixed_name):
            _, errors_1, _ = set_all_readsets_release_status([dataset_1.id], ReleaseStatus.RELEASED, self.currentuser)
            _, errors_2, _ = set_all_readsets_release_status([dataset_2.id], ReleaseStatus.RELEASED, self.currentuser)

        self.assertEqual(errors_1 + errors_2, [])
        names = [name for name in os.listdir(released_dir) if name.endswith(".json")]
        self.assertEqual(len(set(names)), 2)
        self.assertTrue(all(name.startswith("released_P031553_2026-01-01_00-00-00_") for name in names))

    def test_set_datasets_release_status_block_released_writes_recall_file(self):
        _, released_dir = self._use_trigger_folders()
        dataset = self._make_dataset(self.project, lane=1)
        set_all_readsets_release_status([dataset.id], ReleaseStatus.RELEASED, self.currentuser)
        admin = User.objects.create_user(username="batch_admin", email="admin@example.com", is_staff=True)

        counts, errors, _ = set_all_readsets_release_status([dataset.id], ReleaseStatus.BLOCKED, admin)

        self.assertEqual(errors, [])
        self.assertEqual(counts, {dataset.id: 1})
        actions = sorted(file["data_release_action"] for file in self._read_trigger_files(released_dir))
        self.assertEqual(actions, ["recalled", "released"])

    def test_set_datasets_release_status_block_never_released_writes_no_file(self):
        _, released_dir = self._use_trigger_folders()
        dataset = self._make_dataset(self.project, lane=1)

        counts, errors, _ = set_all_readsets_release_status([dataset.id], ReleaseStatus.BLOCKED, self.currentuser)

        self.assertEqual(errors, [])
        self.assertEqual(counts, {dataset.id: 1})
        self.assertEqual(self._read_trigger_files(released_dir), [])
        self.assertEqual(Readset.objects.get(dataset=dataset).release_status, ReleaseStatus.BLOCKED)

    def test_set_datasets_release_status_reset_by_staff_writes_recall_file(self):
        _, released_dir = self._use_trigger_folders()
        dataset = self._make_dataset(self.project, lane=1)
        set_all_readsets_release_status([dataset.id], ReleaseStatus.RELEASED, self.currentuser)
        admin = User.objects.create_user(username="batch_admin", email="admin@example.com", is_staff=True)

        _, errors, _ = set_all_readsets_release_status([dataset.id], ReleaseStatus.AVAILABLE, admin)

        self.assertEqual(errors, [])
        readset = Readset.objects.get(dataset=dataset)
        self.assertEqual(readset.release_status, ReleaseStatus.AVAILABLE)
        self.assertIsNone(readset.release_status_timestamp)
        self.assertIsNone(readset.released_by)
        recalled = [file for file in self._read_trigger_files(released_dir) if file["data_release_action"] == "recalled"]
        self.assertEqual(len(recalled), 1)

    def test_set_datasets_release_status_reset_by_non_staff_is_refused(self):
        _, released_dir = self._use_trigger_folders()
        dataset = self._make_dataset(self.project, lane=1)
        user = User.objects.create_user(username="batch_pm", email="pm@example.com", is_staff=False)

        counts, errors, _ = set_all_readsets_release_status([dataset.id], ReleaseStatus.AVAILABLE, user)

        self.assertIsNone(counts)
        self.assertTrue(errors)
        self.assertEqual(self._read_trigger_files(released_dir), [])

    def test_set_datasets_release_status_refused_dataset_changes_nothing(self):
        _, released_dir = self._use_trigger_folders()
        valid = self._make_dataset(self.project, lane=1)
        not_validated = self._make_dataset(self.project, lane=2, validation_status=ValidationStatus.AVAILABLE)
        no_parent_project = self._make_dataset(self.project_without_external, lane=3)
        released_before = self._make_dataset(self.project, lane=4)
        set_all_readsets_release_status([released_before.id], ReleaseStatus.RELEASED, self.currentuser)
        for file_name in os.listdir(released_dir):
            os.remove(os.path.join(released_dir, file_name))
        user = User.objects.create_user(username="batch_pm", email="pm@example.com", is_staff=False)

        counts, errors, _ = set_all_readsets_release_status([valid.id, not_validated.id, no_parent_project.id, released_before.id], ReleaseStatus.RELEASED, user)

        self.assertIsNone(counts)
        self.assertEqual(len(errors), 2)
        self.assertTrue(any(f"Dataset {not_validated.id}" in error and "not validated" in error for error in errors))
        self.assertTrue(any(f"Dataset {no_parent_project.id}" in error and "external project id" in error for error in errors))
        self.assertEqual(Readset.objects.get(dataset=valid).release_status, ReleaseStatus.AVAILABLE)
        self.assertEqual(Readset.objects.get(dataset=released_before).released_by, self.currentuser)
        self.assertEqual(self._read_trigger_files(released_dir), [])

    def test_set_datasets_release_status_file_write_failure_rolls_back(self):
        self._use_trigger_folders()
        dataset = self._make_dataset(self.project, lane=1)

        with mock.patch("fms_core.services.dataset._write_trigger_files", side_effect=Exception("disk full")):
            counts, errors, _ = set_all_readsets_release_status([dataset.id], ReleaseStatus.RELEASED, self.currentuser)

        self.assertIsNone(counts)
        self.assertTrue(errors)
        self.assertEqual(Readset.objects.get(dataset=dataset).release_status, ReleaseStatus.AVAILABLE)

    def test_set_datasets_release_status_writes_batch_of_one(self):
        _, released_dir = self._use_trigger_folders()
        dataset = self._make_dataset(self.project, lane=1)
        readset = Readset.objects.get(dataset=dataset)

        counts, errors, _ = set_datasets_release_status({dataset.id: {readset.id: ReleaseStatus.RELEASED}}, self.currentuser)

        self.assertEqual(errors, [])
        self.assertEqual(counts, {dataset.id: 1})
        files = self._read_trigger_files(released_dir)
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0]["datasets"][0]["dataset_id"], dataset.id)
        self.assertEqual(files[0]["datasets"][0]["lane"], 1)
        self.assertEqual(files[0]["datasets"][0]["run_id"], self.experiment_run.id)
        self.assertEqual(len(files[0]["datasets"][0]["files"]), 2)
        self.assertEqual(files[0]["action_user_email"], self.currentuser.email)

    def _make_pm(self) -> User:
        return User.objects.create_user(username="release_pm", email="pm@example.com", is_staff=False)

    def test_set_datasets_release_status_mixed_statuses_in_one_dataset(self):
        _, released_dir = self._use_trigger_folders()
        dataset = self._make_dataset(self.project, lane=1, readset_count=2)
        readset_1, readset_2 = Readset.objects.filter(dataset=dataset).order_by("id")

        counts, errors, _ = set_datasets_release_status({dataset.id: {readset_1.id: ReleaseStatus.RELEASED, readset_2.id: ReleaseStatus.BLOCKED}}, self.currentuser)

        self.assertEqual(errors, [])
        self.assertEqual(counts, {dataset.id: 2})
        files = self._read_trigger_files(released_dir)
        self.assertEqual([file["data_release_action"] for file in files], ["released"])
        self.assertEqual([file_entry["readset_id"] for file_entry in files[0]["datasets"][0]["files"].values()], [readset_1.id, readset_1.id])
        readset_1.refresh_from_db()
        readset_2.refresh_from_db()
        self.assertEqual(readset_1.release_status, ReleaseStatus.RELEASED)
        self.assertEqual(readset_2.release_status, ReleaseStatus.BLOCKED)

    def test_set_datasets_release_status_non_staff_recalls_one_readset(self):
        _, released_dir = self._use_trigger_folders()
        dataset = self._make_dataset(self.project, lane=1, readset_count=2)
        readset_1, readset_2 = Readset.objects.filter(dataset=dataset).order_by("id")
        set_all_readsets_release_status([dataset.id], ReleaseStatus.RELEASED, self.currentuser)

        counts, errors, _ = set_datasets_release_status({dataset.id: {readset_1.id: ReleaseStatus.BLOCKED}}, self._make_pm())

        self.assertEqual(errors, [])
        self.assertEqual(counts, {dataset.id: 1})
        recalled = [file for file in self._read_trigger_files(released_dir) if file["data_release_action"] == "recalled"]
        self.assertEqual(len(recalled), 1)
        self.assertEqual({file_entry["readset_id"] for file_entry in recalled[0]["datasets"][0]["files"].values()}, {readset_1.id})
        readset_2.refresh_from_db()
        self.assertEqual(readset_2.release_status, ReleaseStatus.RELEASED)

    def test_set_all_readsets_release_status_non_staff_blocks_released_dataset(self):
        _, released_dir = self._use_trigger_folders()
        dataset = self._make_dataset(self.project, lane=1)
        set_all_readsets_release_status([dataset.id], ReleaseStatus.RELEASED, self.currentuser)

        counts, errors, _ = set_all_readsets_release_status([dataset.id], ReleaseStatus.BLOCKED, self._make_pm())

        self.assertEqual(errors, [])
        self.assertEqual(counts, {dataset.id: 1})
        recalled = [file for file in self._read_trigger_files(released_dir) if file["data_release_action"] == "recalled"]
        self.assertEqual(len(recalled), 1)

    def test_set_datasets_release_status_partly_available_is_refused(self):
        _, released_dir = self._use_trigger_folders()
        dataset = self._make_dataset(self.project, lane=1, readset_count=2)
        readset_1, _ = Readset.objects.filter(dataset=dataset).order_by("id")

        counts, errors, _ = set_datasets_release_status({dataset.id: {readset_1.id: ReleaseStatus.RELEASED}}, self.currentuser)

        self.assertIsNone(counts)
        self.assertTrue(any("subset" in error for error in errors))
        self.assertFalse(Readset.objects.filter(dataset=dataset).exclude(release_status=ReleaseStatus.AVAILABLE).exists())
        self.assertEqual(self._read_trigger_files(released_dir), [])

    def test_set_datasets_release_status_readset_of_other_dataset_is_refused(self):
        _, released_dir = self._use_trigger_folders()
        dataset_1 = self._make_dataset(self.project, lane=1)
        dataset_2 = self._make_dataset(self.project, lane=2)
        readset_1 = Readset.objects.get(dataset=dataset_1)
        readset_2 = Readset.objects.get(dataset=dataset_2)

        counts, errors, _ = set_datasets_release_status({dataset_1.id: {readset_1.id: ReleaseStatus.RELEASED, readset_2.id: ReleaseStatus.RELEASED}}, self.currentuser)

        self.assertIsNone(counts)
        self.assertTrue(any(f"Readset {readset_2.id} is not in Dataset {dataset_1.id}" in error for error in errors))
        self.assertFalse(Readset.objects.filter(dataset__in=[dataset_1, dataset_2]).exclude(release_status=ReleaseStatus.AVAILABLE).exists())
        self.assertEqual(self._read_trigger_files(released_dir), [])

    def test_set_datasets_release_status_lane_not_validated_is_refused(self):
        _, released_dir = self._use_trigger_folders()
        dataset = self._make_dataset(self.project, lane=1, validation_status=ValidationStatus.AVAILABLE)
        readset = Readset.objects.get(dataset=dataset)

        counts, errors, _ = set_datasets_release_status({dataset.id: {readset.id: ReleaseStatus.RELEASED}}, self.currentuser)

        self.assertIsNone(counts)
        self.assertTrue(any("not validated" in error for error in errors))
        self.assertEqual(Readset.objects.get(dataset=dataset).release_status, ReleaseStatus.AVAILABLE)
        self.assertEqual(self._read_trigger_files(released_dir), [])

    def test_set_datasets_release_status_reset_by_non_staff_is_refused(self):
        _, released_dir = self._use_trigger_folders()
        dataset = self._make_dataset(self.project, lane=1)
        readset = Readset.objects.get(dataset=dataset)
        set_all_readsets_release_status([dataset.id], ReleaseStatus.RELEASED, self.currentuser)

        counts, errors, _ = set_datasets_release_status({dataset.id: {readset.id: ReleaseStatus.AVAILABLE}}, self._make_pm())

        self.assertIsNone(counts)
        self.assertTrue(any("staff" in error for error in errors))
        self.assertEqual(Readset.objects.get(dataset=dataset).release_status, ReleaseStatus.RELEASED)
        self.assertFalse(any(file["data_release_action"] == "recalled" for file in self._read_trigger_files(released_dir)))

    def test_set_experiment_run_lane_validation_status_passed_writes_validated_file(self):
        validated_dir, _ = self._use_trigger_folders()
        dataset = self._make_dataset(self.project, lane=1, validation_status=ValidationStatus.AVAILABLE)

        count, errors, _ = set_experiment_run_lane_validation_status(self.experiment_run.id, 1, ValidationStatus.PASSED, self.currentuser)

        self.assertEqual(errors, [])
        self.assertEqual(count, 1)
        files = self._read_trigger_files(validated_dir)
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0]["data_release_action"], "validated")
        self.assertNotIn("project_names", files[0])
        self.assertEqual(len(files[0]["datasets"]), 1)
        self.assertEqual(files[0]["datasets"][0]["project_name"], "MY_NAME_IS_PROJECT")
        self.assertEqual(files[0]["datasets"][0]["dataset_id"], dataset.id)
        self.assertEqual(len(files[0]["datasets"][0]["files"]), 2)
