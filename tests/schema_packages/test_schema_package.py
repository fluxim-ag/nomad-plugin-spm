import logging

from nomad.datamodel import EntryArchive

from spm.schema_packages.schema_package import JV, Device, Stress


def normalized_device(upload, data_file, dut_index):
    device = Device(name='pixel', data_file=data_file, dut_index=dut_index)
    archive = EntryArchive(m_context=upload, data=device)
    device.normalize(archive, logging.getLogger())
    return device


def test_device_reads_jv_from_data_file(upload):
    device = normalized_device(upload, 'jv.tdms', 1)
    (process,) = device.processes
    assert isinstance(process, JV)
    assert process.step_type == 'JV'
    assert len(process.current_forwards) == len(process.voltage_forwards) > 0
    assert str(process.scan_rate.units) == 'volt / second'


def test_device_reads_stress_from_data_file(upload):
    device = normalized_device(upload, 'stressing.tdms', 0)
    (process,) = device.processes
    assert isinstance(process, Stress)
    assert len(process.current) == len(process.time) > 0
    assert process.setpoint_unit == 'V'


def test_normalizing_again_replaces_the_process(upload):
    device = normalized_device(upload, 'jv.tdms', 0)
    device.normalize(EntryArchive(m_context=upload, data=device), logging.getLogger())
    assert len(device.processes) == 1


def test_device_without_data_file_is_left_alone(upload):
    device = normalized_device(upload, None, None)
    assert device.processes == []
