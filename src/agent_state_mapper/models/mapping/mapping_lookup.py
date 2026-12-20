from ...models.intra import State
from .csv_mapping_row import CSVMappingRow

type MappingLookup = dict[str, dict[State, list[CSVMappingRow]]]
