import os
import pathlib
import tempfile
import unittest
from unittest import mock

# Your module imported assuming working directory
# is root of repository. See workflow in repository
# for example running of test cases.
import entrypoint as ep


class TestMetadataPath(unittest.TestCase):

    def setUp(self):
        self.ds_path = pathlib.Path("/tmp/released-dataset")

    def test_default_reads_from_dataset(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(ep.workspace_metadata_path())
            self.assertEqual(
                ep.resolve_metadata_path(self.ds_path, ".zenodo.json"),
                self.ds_path / ".zenodo.json",
            )

    def test_empty_input_reads_from_dataset(self):
        env = {"INPUT_METADATA_FILE": "  ", "GITHUB_WORKSPACE": "/ws"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(
                ep.resolve_metadata_path(self.ds_path, ".zenodo.json"),
                self.ds_path / ".zenodo.json",
            )

    def test_input_reads_from_workspace(self):
        env = {"INPUT_METADATA_FILE": "build/zenodo.json", "GITHUB_WORKSPACE": "/ws"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(
                ep.resolve_metadata_path(self.ds_path, ".zenodo.json"),
                pathlib.Path("/ws/build/zenodo.json"),
            )

    def test_workspace_file_is_found(self):
        with tempfile.TemporaryDirectory() as ws:
            (pathlib.Path(ws) / ".zenodo.json").write_text("{}")
            env = {"INPUT_METADATA_FILE": ".zenodo.json", "GITHUB_WORKSPACE": ws}
            with mock.patch.dict(os.environ, env, clear=True):
                self.assertTrue(ep.workspace_metadata_path().is_file())


if __name__ == "__main__":
    unittest.main()
