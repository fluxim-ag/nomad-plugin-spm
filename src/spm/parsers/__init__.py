from nomad.config.models.plugins import ParserEntryPoint


class SpmTdmsParserEntryPoint(ParserEntryPoint):
    def load(self):
        from spm.parsers.parser import SpmTdmsParser

        return SpmTdmsParser(**self.model_dump())


parser_entry_point = SpmTdmsParserEntryPoint(
    name='SpmTdmsParser',
    description='Parser for SPM .tdms files (JV and Stressing measurements).',
    mainfile_name_re=r'.*\.tdms$',
    mainfile_binary_header_re=rb'^TDSm',
)
