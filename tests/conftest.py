import os
import shutil

import pytest
from nomad.datamodel.context import Context

DATA = os.path.join(os.path.dirname(__file__), 'data')


class FakeUploadContext(Context):
    """Stands in for NOMAD's server context: raw files live in `root`."""

    def __init__(self, root):
        super().__init__()
        self.root = str(root)
        self.processed = []

    @property
    def upload_id(self):
        return 'test_upload'

    def raw_path_exists(self, path):
        return os.path.exists(os.path.join(self.root, path))

    def raw_file(self, path, mode='r'):
        full = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        return open(full, mode)

    def process_updated_raw_file(self, path, allow_modify=False):
        self.processed.append(path)


@pytest.fixture
def upload(tmp_path):
    """A fake upload holding copies of the sample .tdms files."""
    for name in ('jv.tdms', 'stressing.tdms'):
        shutil.copy(os.path.join(DATA, name), tmp_path / name)
    return FakeUploadContext(tmp_path)
