import json
import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nomad.datamodel.datamodel import EntryArchive
    from structlog.stdlib import BoundLogger

from nomad.parsing.parser import MatchingParser
from nomad.utils import generate_entry_id

from spm.parsers.my_extractor import SpmTDMS
from spm.schema_packages.schema_package import SensorLog, SpmMeasurement


def create_archive(entry_dict: dict, context, filename: str, logger) -> str | None:
    """
    Write `entry_dict` as `filename` (an .archive.json) into the upload, unless
    that file already exists, and return a reference to its data section.

    Never overwriting is what keeps users' edits when the upload is reprocessed.
    """
    try:
        exists = context.raw_path_exists(filename)
    except (AttributeError, NotImplementedError):
        # e.g. `nomad parse` on the command line: there is no upload to write to.
        logger.warning('no upload context, Device entries not created')
        return None
    if not exists:
        with context.raw_file(filename, 'w') as outfile:
            json.dump({'data': entry_dict}, outfile)
        context.process_updated_raw_file(filename, allow_modify=True)
    entry_id = generate_entry_id(context.upload_id, filename)
    return f'../uploads/{context.upload_id}/archive/{entry_id}#data'


class SpmTdmsParser(MatchingParser):
    def parse(
        self,
        mainfile: str,
        archive: 'EntryArchive',
        logger: 'BoundLogger',
        child_archives: dict[str, 'EntryArchive'] = None,
    ) -> None:
        tdms = SpmTDMS(mainfile)
        start_time, stop_time = tdms.read_timing()
        name = tdms.read_property('name') or os.path.basename(mainfile)

        measurement = SpmMeasurement(
            name=name,
            measurement_type=tdms.read_measurement_type(),
            recipe_name=tdms.read_property('recipe_name'),
            recipe_uid=tdms.read_property('recipe_uid'),
            measuring_session_uid=tdms.read_property('measuring_session_uid'),
            app_version=(tdms.read_property('app_version') or '').strip() or None,
            start_time=start_time,
            stop_time=stop_time,
            comment=tdms.read_property('comment') or None,
            duts=tdms.read_duts(),
        )
        # Every file has start/stop values per sensor; Stressing files also log
        # them over time.
        logged = tdms.read_sensors_names()
        timestamps = tdms.read_sensor_timestamps() if logged else None
        for sensor in dict.fromkeys(tdms.bounds.get('sensors_names', []) + logged):
            log = SensorLog(name=sensor)
            if sensor in tdms.bounds.get('sensors_names', []):
                bounds = tdms.read_sensor_bounds(sensor)
                log.unit = bounds['unit']
                log.start_value = bounds['start']
                log.stop_value = bounds['stop']
            if sensor in logged:
                log.unit = tdms.read_sensor_unit(sensor) or log.unit
                log.time = timestamps
                log.values = tdms.read_sensor_data(sensor)
            measurement.sensors.append(log)
        archive.data = measurement

        if not (tdms.is_jv() or tdms.is_stressing()):
            logger.warning(
                'unknown measurement type, no Device entries created',
                type=tdms.read_measurement_type(),
            )
            return

        # One editable Device entry per selected DUT, next to the .tdms file.
        raw_path = archive.metadata.mainfile if archive.metadata else None
        if not raw_path:
            logger.warning('mainfile path unknown, Device entries not created')
            return
        folder, filename = os.path.split(raw_path)
        stem = os.path.splitext(filename)[0]
        references = []
        for dut in tdms.read_duts():
            device = {
                'm_def': 'spm.schema_packages.schema_package.Device',
                'name': f'{tdms.read_property("recipe_name") or stem} DUT {dut + 1}',
                'data_file': raw_path,
                'dut_index': dut,
            }
            ref = create_archive(
                device,
                archive.m_context,
                os.path.join(folder, f'{stem}_dut{dut}.archive.json').replace(
                    '\\', '/'
                ),
                logger,
            )
            if ref:
                references.append(ref)
        if references:
            measurement.devices = references
