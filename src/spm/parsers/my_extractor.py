"""Reads the .tdms files written by the SPM software.

This module only knows about the file layout. It has no NOMAD imports, so it can
be used and tested on its own.
"""

import json
from datetime import datetime, timedelta, timezone
from typing import IO

import numpy as np
from nptdms import TdmsFile

# LabVIEW timestamps count seconds from 1904-01-01 UTC.
LV_EPOCH = datetime(1904, 1, 1, tzinfo=timezone.utc)

# Values of the file property 'type'.
JV_TYPE = 'IV'
STRESSING_TYPE = 'Stressing'


def lv_time_to_datetime(lv_time: float) -> datetime | None:
    """Convert a LabVIEW timestamp to a UTC datetime. 0 means 'not set'."""
    if not lv_time:
        return None
    return LV_EPOCH + timedelta(seconds=lv_time)


def lv_time_to_iso8601_utc(lv_time: float) -> str | None:
    dt = lv_time_to_datetime(lv_time)
    if dt is None:
        return None
    return dt.isoformat(timespec='milliseconds').replace('+00:00', 'Z')


class SpmTDMS:
    def __init__(self, source: 'str | IO[bytes]'):
        """`source` is a path or a binary file object."""
        if isinstance(source, str):
            with open(source, 'rb') as f:
                self.tdms = TdmsFile.read(f)
        else:
            self.tdms = TdmsFile.read(source)
        self.properties = self.tdms.properties
        group_names = [g.name for g in self.tdms.groups()]
        self.sensor_logging = (
            self.tdms['sensor_logging'] if 'sensor_logging' in group_names else None
        )
        self.channel_names = (
            [c.name for c in self.sensor_logging.channels() if c.name != 'time']
            if self.sensor_logging is not None
            else []
        )
        self.bounds = json.loads(self.properties.get('sensor_data_bounds', '{}'))

    # ---- file metadata -------------------------------------------------------

    def read_measurement_type(self) -> str:
        """'IV' for JV sweeps, 'Stressing' for stress measurements."""
        return self.properties['type']

    def is_jv(self) -> bool:
        return self.read_measurement_type() == JV_TYPE

    def is_stressing(self) -> bool:
        return self.read_measurement_type() == STRESSING_TYPE

    def read_property(self, name: str, default=None):
        return self.properties.get(name, default)

    def read_timing(self) -> tuple[datetime | None, datetime | None]:
        """Return start and stop as UTC datetimes; None when not recorded."""
        return (
            lv_time_to_datetime(self.properties.get('start_time', 0)),
            lv_time_to_datetime(self.properties.get('stop_time', 0)),
        )

    def read_duts(self) -> list[int]:
        """Return the selected DUTs, 0-indexed."""
        selection = json.loads(self.properties['pixel_selection'])
        return [i for i, selected in enumerate(selection) if int(selected) == 1]

    def read_setpoint(self, dut_index: int) -> tuple[float, str] | None:
        """Stressing only: (value, unit) of the DUT's setpoint."""
        setpoints = json.loads(self.properties.get('setpoints', '[]'))
        if dut_index >= len(setpoints):
            return None
        value, unit = setpoints[dut_index]
        return float(value), unit

    # ---- sensor logging ------------------------------------------------------

    def read_sensors_names(self) -> list[str]:
        return self.channel_names

    def read_sensor_timestamps(self) -> np.ndarray:
        return self.sensor_logging['time'][:]

    def read_sensor_data(self, sensor_name: str) -> np.ndarray:
        return self.sensor_logging[sensor_name][:]

    def read_sensor_unit(self, sensor_name: str) -> str | None:
        return self.sensor_logging[sensor_name].properties.get('unit')

    def read_sensor_bounds(self, sensor_name: str) -> dict:
        names = self.bounds['sensors_names']
        if sensor_name not in names:
            raise KeyError(f"'{sensor_name}' not in sensor_data_bounds: {names}")
        i = names.index(sensor_name)
        return {
            'start': self.bounds['sensors_start_values'][i],
            'stop': self.bounds['sensors_stop_values'][i],
            'unit': self.bounds['sensors_units'][i],
        }

    # ---- per-DUT data --------------------------------------------------------

    def _find_group(self, channel_name: str):
        for group in self.tdms.groups():
            if channel_name in group:
                return group
        return None

    def read_jv_data(self, dut_index: int) -> dict[str, np.ndarray]:
        group = self._find_group(f'{dut_index}_current_forwards')
        if group is None:
            raise KeyError(f'DUT {dut_index} not found')
        return {
            name: group[f'{dut_index}_{name}'][:]
            for name in (
                'current_forwards',
                'current_backwards',
                'voltage_forwards',
                'voltage_backwards',
            )
        }

    def read_stressing_data(self, dut_index: int) -> dict[str, np.ndarray]:
        """Return stress current, voltage and time (s from start) of one DUT."""
        group = self._find_group(f'{dut_index}_stress_current')
        if group is None:
            raise KeyError(f'DUT {dut_index} not found')
        return {
            'stress_current': group[f'{dut_index}_stress_current'][:],
            'stress_voltage': group[f'{dut_index}_stress_voltage'][:],
            'time': self.tdms['Timing']['dut_time'][:],
        }
