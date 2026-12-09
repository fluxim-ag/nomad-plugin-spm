from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nomad.datamodel.datamodel import EntryArchive
    from structlog.stdlib import BoundLogger

from nomad.config import config
from nomad.datamodel.data import ArchiveSection, EntryData
from nomad.datamodel.metainfo.annotations import (
    BrowserAnnotation,
    ELNAnnotation,
    ELNComponentEnum,
)
from nomad.metainfo import Datetime, MEnum, Quantity, SchemaPackage, Section, SubSection

configuration = config.get_plugin_entry_point(
    'spm.schema_packages:schema_package_entry_point'
)

m_package = SchemaPackage()


class Process(ArchiveSection):
    """A single step carried out on a device."""

    start_time = Quantity(
        type=Datetime,
        description='When the process was started.',
    )
    step_type = Quantity(
        type=MEnum('JV', 'STRESS'),
        description='Type of measurement.',
    )


class JV(Process):
    """A JV sweep, forwards and backwards."""

    m_def = Section(
        a_plot=[
            {
                'label': 'JV curve',
                'x': ['voltage_forwards', 'voltage_backwards'],
                'y': ['current_forwards', 'current_backwards'],
            }
        ]
    )

    current_forwards = Quantity(type=float, shape=['*'], unit='A')
    current_backwards = Quantity(type=float, shape=['*'], unit='A')
    voltage_forwards = Quantity(type=float, shape=['*'], unit='V')
    voltage_backwards = Quantity(type=float, shape=['*'], unit='V')

    start_voltage = Quantity(type=float, unit='V')
    stop_voltage = Quantity(type=float, unit='V')
    scan_rate = Quantity(type=float, unit='V/s')
    settling_time = Quantity(type=float, unit='s')


class Stress(Process):
    """A stress measurement: current and voltage over time."""

    m_def = Section(
        a_plot=[
            {'label': 'Current', 'x': 'time', 'y': 'current'},
            {'label': 'Voltage', 'x': 'time', 'y': 'voltage'},
        ]
    )

    current = Quantity(type=float, shape=['*'], unit='A')
    voltage = Quantity(type=float, shape=['*'], unit='V')
    time = Quantity(
        type=float,
        shape=['*'],
        unit='s',
        description='Time since the start of the measurement.',
    )
    duration = Quantity(type=float, unit='s')
    setpoint = Quantity(type=float, description='Setpoint value, see setpoint_unit.')
    setpoint_unit = Quantity(type=str)


class Device(EntryData):
    """
    One device under test (DUT) in one measurement file.

    The parser creates this entry once, as an editable .archive.json next to the
    .tdms file. The measured data in `processes` is read again from `data_file`
    each time the entry is processed, while name, sample and notes keep whatever
    users entered.
    """

    name = Quantity(
        type=str,
        description='A short name for this device.',
        a_eln=ELNAnnotation(component=ELNComponentEnum.StringEditQuantity),
    )
    sample_name = Quantity(
        type=str,
        description='The sample that device is part of.',
        a_eln=ELNAnnotation(component=ELNComponentEnum.StringEditQuantity),
    )
    notes = Quantity(
        type=str,
        description='Free-text notes.',
        a_eln=ELNAnnotation(component=ELNComponentEnum.RichTextEditQuantity),
    )
    data_file = Quantity(
        type=str,
        description='The .tdms file this device was measured in, relative to the upload.',
        a_browser=BrowserAnnotation(adaptor='RawFileAdaptor'),
    )
    dut_index = Quantity(
        type=int,
        description='0-indexed position of the DUT in the measurement file.',
    )
    processes = SubSection(section=Process, repeats=True)

    def normalize(self, archive: 'EntryArchive', logger: 'BoundLogger') -> None:
        super().normalize(archive, logger)
        if not self.data_file or self.dut_index is None:
            return

        from spm.parsers.my_extractor import SpmTDMS

        try:
            with archive.m_context.raw_file(self.data_file, 'rb') as f:
                tdms = SpmTDMS(f)
        except Exception as e:
            logger.error(
                'could not read data_file', data_file=self.data_file, exc_info=e
            )
            return

        process = process_from_tdms(tdms, self.dut_index, logger)
        self.processes = [process] if process is not None else []


def process_from_tdms(tdms, dut_index: int, logger: 'BoundLogger') -> Process | None:
    """Build the JV or Stress process of one DUT from an `SpmTDMS`."""
    start_time, _ = tdms.read_timing()

    if tdms.is_jv():
        data = tdms.read_jv_data(dut_index)
        return JV(
            step_type='JV',
            start_time=start_time,
            start_voltage=tdms.read_property('start_voltage'),
            stop_voltage=tdms.read_property('stop_voltage'),
            scan_rate=tdms.read_property('scan_rate'),
            settling_time=tdms.read_property('settling_time'),
            **data,
        )

    if tdms.is_stressing():
        data = tdms.read_stressing_data(dut_index)
        setpoint = tdms.read_setpoint(dut_index)
        return Stress(
            step_type='STRESS',
            start_time=start_time,
            current=data['stress_current'],
            voltage=data['stress_voltage'],
            time=data['time'],
            duration=tdms.read_property('duration'),
            setpoint=setpoint[0] if setpoint else None,
            setpoint_unit=setpoint[1] if setpoint else None,
        )

    logger.warning('unknown measurement type', type=tdms.read_measurement_type())
    return None


class SensorLog(ArchiveSection):
    """One environment sensor logged during the measurement."""

    m_def = Section(a_plot=[{'x': 'time', 'y': 'values'}])

    name = Quantity(type=str)
    unit = Quantity(type=str, description='Unit of the values, as written in the file.')
    start_value = Quantity(
        type=float, description='Value at the start of the measurement.'
    )
    stop_value = Quantity(
        type=float, description='Value at the end of the measurement.'
    )
    time = Quantity(
        type=float,
        shape=['*'],
        unit='s',
        description='Logging times. Only Stressing files log sensors over time.',
    )
    values = Quantity(type=float, shape=['*'])


class SpmMeasurement(EntryData):
    """
    The entry of a .tdms file itself: file metadata, the environment sensors and
    links to the editable Device entry of each measured DUT. It is regenerated
    whenever the upload is reprocessed, so it is not meant to be edited.
    """

    name = Quantity(type=str)
    measurement_type = Quantity(type=str, description="'IV' (JV) or 'Stressing'.")
    recipe_name = Quantity(type=str)
    recipe_uid = Quantity(type=str)
    measuring_session_uid = Quantity(type=str)
    app_version = Quantity(type=str)
    start_time = Quantity(type=Datetime)
    stop_time = Quantity(type=Datetime)
    comment = Quantity(type=str)
    duts = Quantity(type=int, shape=['*'], description='Selected DUTs, 0-indexed.')
    devices = Quantity(
        type=Device,
        shape=['*'],
        description='The editable Device entry of each selected DUT.',
    )
    sensors = SubSection(section=SensorLog, repeats=True)


m_package.__init_metainfo__()
