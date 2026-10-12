"""
Template Component main class.

"""
import csv
import logging

from keboola.component.base import ComponentBase
from keboola.component.exceptions import UserException

from client import NewsApiClient, NewsApiClientException

# configuration variables
KEY_API_TOKEN = '#api_token'
KEY_COUNTRY_CODE = "country_code"
KEY_CATEGORY = "category"
KEY_QUERY = "query"

COUNTRY_CODES = ["us", "cz"]
CATEGORIES = ["business", "entertainment", "general", "health", "science", "sports", "technology"]

REQUIRED_PARAMETERS = [KEY_API_TOKEN]
REQUIRED_IMAGE_PARS = []


class Component(ComponentBase):
    def __init__(self):
        super().__init__()

    def run(self):
        self.validate_configuration_parameters(REQUIRED_PARAMETERS)
        self.validate_image_parameters(REQUIRED_IMAGE_PARS)
        params = self.configuration.parameters

        api_token = params.get(KEY_API_TOKEN)

        client = NewsApiClient(api_token)
        logging.info("Fetching Top Headlines for US")

        country_code = params.get(KEY_COUNTRY_CODE)
        category = params.get(KEY_CATEGORY)
        query = params.get(KEY_QUERY)

        try:
            top_headlines, top_headlines_cols = client.get_top_headlines(country_code=country_code, category=category,
                                                                         query=query)
        except NewsApiClientException as news_api_exc:
            raise UserException(news_api_exc) from news_api_exc

        top_headlines_table = self.create_out_table_definition("top_headlines.csv", columns=top_headlines_cols)

        logging.info("Success Top Headlines for US")

        with open(top_headlines_table.full_path, 'w') as out:
            writer = csv.DictWriter(out, top_headlines_table.columns)
            for headline in top_headlines:
                writer.writerow(headline)

        self.write_manifest(top_headlines_table)


"""
        Main entrypoint
"""
if __name__ == "__main__":
    try:
        comp = Component()
        # this triggers the run method by default and is controlled by the configuration.action parameter
        comp.execute_action()
    except UserException as exc:
        logging.exception(exc)
        exit(1)
    except Exception as exc:
        logging.exception(exc)
        exit(2)
