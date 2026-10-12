import os

from kbcstorage.tables import Tables

URL_SUFFIXES = {"US": ".keboola.com",
                "EU": ".eu-central-1.keboola.com",
                "AZURE-EU": ".north-europe.azure.keboola.com",
                "CURRENT_STACK": os.environ.get('KBC_STACKID', 'connection.keboola.com').replace('connection', '')}

"""
Various Adhoc scripts for KBC api manipulations.

"""


def delete_table_rows(token, region, table_id, column, operator: str, values: list[str]):
    """
    Create a new table from CSV file.

    Args:
        values:
        token:
        column:
        operator:
        table_id (str):
        region: 'US' or 'EU'

    Returns:
        table_id (str): Id of the created table.

    Raises:
        requests.HTTPError: If the API request fails.
    """
    cl = Tables('https://connection' + URL_SUFFIXES[region], token)

    url = f'{cl.base_url}/{table_id}/rows'
    data = {
        "whereColumn": column,
        "whereOperator": operator,
        "whereValues": values
    }
    return cl._delete(url, json=data)
