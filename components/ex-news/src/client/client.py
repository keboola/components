from keboola.http_client import HttpClient
from requests.exceptions import HTTPError

BASE_URL = "https://newsapi.org/v2/"
ENDPOINT_TOP_HEADLINES = "top-headlines"

TOP_HEADLINES_COLUMNS = ['source', 'author', 'title', 'description', 'url', 'urlToImage', 'publishedAt', 'content']


class NewsApiClientException(Exception):
    pass


class NewsApiClient(HttpClient):
    def __init__(self, token):
        self.token = token
        super().__init__(BASE_URL)

    def get_top_headlines(self, country_code, category, query):
        parameters = {"apiKey": self.token}
        if country_code:
            parameters["country"] = country_code
        if category:
            parameters["category"] = category
        if query:
            parameters["q"] = query
        try:
            return self.get(endpoint_path=ENDPOINT_TOP_HEADLINES, params=parameters).get(
                "articles"), TOP_HEADLINES_COLUMNS
        except HTTPError as http_err:
            raise NewsApiClientException(http_err) from http_err
