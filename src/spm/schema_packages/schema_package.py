from typing import (
    TYPE_CHECKING,
)

if TYPE_CHECKING:
    pass

from nomad.config import config
from nomad.datamodel.metainfo.annotations import ELNAnnotation
from nomad.metainfo import Quantity, SchemaPackage

configuration = config.get_plugin_entry_point(
    'spm.schema_packages:schema_package_entry_point'
)

from nomad.datamodel.data import ArchiveSection, EntryData
from nomad.metainfo import Datetime, MEnum, SubSection

m_package = SchemaPackage()


class Process(ArchiveSection):
    """A single step carried out on a sample."""

    start_time = Quantity(
        type=Datetime,
        description='When the process was started.',
        a_eln=ELNAnnotation(component='DateTimeEditQuantity'),
    )
    step_type = Quantity(
        type=MEnum('JV', 'STRESS'),
        description='Type of measurement.',
        a_eln=ELNAnnotation(component='EnumEditQuantity'),
    )

class JV(Process):
    current = Quantity(
        type=float,
        shape=['*'],
        description='Current in A',
    )

    voltage = Quantity(
            type=float,
            shape=['*'],
            description='Voltage in V',
        )

class Stress(Process):
    current = Quantity(
        type=float,
        shape=['*'],
        description='Current in A',
    )

    voltage = Quantity(
            type=float,
            shape=['*'],
            description='Voltage in V',
        )

    time = Quantity(
            type=Datetime,
            shape=['*'],
            description='Time in seconds',
        )



class Device(EntryData):
    """Dut under test"""

    name = Quantity(
        type=str,
        description='A short name for this device.',
    )
    sample_name = Quantity(
        type=str,
        description='The sample that device is part of.',
    )
    processes = SubSection(section=Process, repeats=True)


m_package.__init_metainfo__()
