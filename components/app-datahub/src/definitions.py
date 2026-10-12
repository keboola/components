from datahub.metadata.schema_classes import (
    StringTypeClass,
    BooleanTypeClass,
    DateTypeClass,
    NumberTypeClass,
    TimeTypeClass)

field_type_mapping = {
    'varchar': StringTypeClass,
    'boolean': BooleanTypeClass,
    'date': DateTypeClass,
    'float': NumberTypeClass,
    'integer': NumberTypeClass,
    'numeric': NumberTypeClass,
    'string': StringTypeClass,
    'character varying': StringTypeClass,
    'text': StringTypeClass,
    'timestamp': TimeTypeClass,
    'timestamp with time zone': TimeTypeClass,
    'timestamp ntz': DateTypeClass,
    'number': NumberTypeClass,
}

jobs_and_requirements = {
    "table-level-metadata.csv": {
        "required_cols":
            ['id', 'project_id', 'org_table_id', 'name', 'description', 'primary_key',
             'rows_count', 'data_size_bytes', 'is_alias', 'is_default', 'bucket_id', 'bucket_name',
             'last_import_date', 'last_change_date', 'source_table_id', 'project_name',
             'table_columns', 'table_level_md'],
        "available_jobs": ["properties", "schema", "tags"]},
    "datajob.csv": {
        "required_cols":
            ['config_id', 'config_name', 'config_created', 'config_component_type', 'config_is_deleted',
             'config_description', 'orchestration_id', 'project_id', 'task_id', 'mode', 'continue_on_failure',
             'enabled', 'phase_id', 'phase_index', 'config_ids', 'config_depends_on'],
        "available_jobs": ["data_lineage"]
    },
    "orchestrations_v2.csv": {
        "required_cols": ["id", "region", "project_id", "name", "description", "created_time", "token_id",
                          "token_description", "version", "is_disabled", "is_deleted"],
        "available_jobs": ["data_lineage"]
    },
    "dataset.csv": {
        "required_cols": ["config_id", "project_id", "project_name", "name", "component_name", "component_type",
                          "storage_inputs_sources", "storage_outputs_destinations", "orchestration_id"],
        "available_jobs": ["data_lineage"]
    },
    "storage-inputs-and-outputs.csv": {
        "required_cols":
            ['id', 'region', 'project_id', 'name', 'component_id',
             'component_name', 'component_type', 'storage_inputs_sources',
             'storage_inputs_destinations', 'storage_outputs_sources',
             'storage_outputs_destinations'],
        "available_jobs": []
    }}
