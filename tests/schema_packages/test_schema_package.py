import os.path

from nomad.client import normalize_all, parse


def test_schema_package():
    test_file = os.path.join('tests', 'data', 'test.archive.yaml')
    entry_archive = parse(test_file)[0]
    normalize_all(entry_archive)

    assert entry_archive.data.message == 'Hello Markus!'

from spm.schema_packages.schema_package import Device, JV

device = Device(name = "pixel-1", sample_name="sample 1")

jv = JV(current = [0.0,0.5,1.0],voltage=[1.0,1.5,2.0])
device.processes.append(jv)

print(device.m_to_json(indent=2))