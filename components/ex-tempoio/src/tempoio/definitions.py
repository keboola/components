table_mappings = {
    "teams": {
        "fieldnames": ['lead_account_id', 'program', 'id', 'links', 'name', 'summary'],
        "primary_key": ['id']
    },
    "worklogs": {
        "fieldnames": ['tempo_worklog_id', 'issue_id', 'description', 'attributes', 'start_date',
                       'author_account_id', 'start_time', 'time_spent_seconds', 'created_at', 'billable_seconds',
                       'updated_at'],
        "primary_key": ['tempo_worklog_id']
    },
    "team_members": {
        "fieldnames": ["team_id", "team_name", "account_id", "role_id", "role_name", "commitment_percent"],
        "primary_key": ["team_id", "account_id", "role_id"]
    }
}
