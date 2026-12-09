import json
import logging
import os

import pytest
from nomad.datamodel import EntryArchive, EntryMetadata

from spm.parsers.my_extractor import SpmTDMS
from spm.parsers.parser import SpmTdmsParser

DATA = os.path.join('tests', 'data')


def test_extractor_jv():
    tdms = SpmTDMS(os.path.join(DATA, 'jv.tdms'))
    assert tdms.is_jv() and not tdms.is_stressing()
    assert tdms.read_duts() == [0, 1, 2, 3]
    start, stop = tdms.read_timing()
    assert start.year == 2026 and stop > start
    data = tdms.read_jv_data(2)
    assert len(data['current_forwards']) == len(data['voltage_forwards'])
    with pytest.raises(KeyError):
        tdms.read_jv_data(7)


def test_extractor_stressing():
    tdms = SpmTDMS(os.path.join(DATA, 'stressing.tdms'))
    assert tdms.is_stressing()
    start, stop = tdms.read_timing()
    assert start is not None and stop is None  # stop_time is 0 in this file
    data = tdms.read_stressing_data(3)
    assert len(data['stress_current']) == len(data['time'])
    assert tdms.read_setpoint(0) == (0.0, 'V')


def parse(upload, filename):
    archive = EntryArchive(m_context=upload, metadata=EntryMetadata(mainfile=filename))
    SpmTdmsParser().parse(
        os.path.join(upload.root, filename), archive, logging.getLogger()
    )
    return archive


@pytest.mark.parametrize(
    'filename, measurement_type', [('jv.tdms', 'IV'), ('stressing.tdms', 'Stressing')]
)
def test_parser_creates_one_device_per_dut(upload, filename, measurement_type):
    archive = parse(upload, filename)

    measurement = archive.data
    assert measurement.measurement_type == measurement_type
    assert list(measurement.duts) == [0, 1, 2, 3]
    assert len(measurement.sensors) >= 6
    assert all(s.start_value is not None for s in measurement.sensors)
    has_time_series = measurement_type == 'Stressing'
    assert (measurement.sensors[0].values is not None) == has_time_series
    stem = filename.removesuffix('.tdms')
    assert upload.processed == [f'{stem}_dut{i}.archive.json' for i in range(4)]

    with open(os.path.join(upload.root, f'{stem}_dut2.archive.json')) as f:
        device = json.load(f)['data']
    assert device['data_file'] == filename
    assert device['dut_index'] == 2


def test_reprocessing_keeps_user_edits(upload):
    parse(upload, 'jv.tdms')
    path = os.path.join(upload.root, 'jv_dut0.archive.json')
    with open(path) as f:
        entry = json.load(f)
    entry['data']['notes'] = 'edited by a user'
    with open(path, 'w') as f:
        json.dump(entry, f)

    parse(upload, 'jv.tdms')

    with open(path) as f:
        assert json.load(f)['data']['notes'] == 'edited by a user'
