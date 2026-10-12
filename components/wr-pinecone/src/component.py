import logging
import openai
import os
import pinecone
from pinecone.core.client.exceptions import ApiException as PineconeApiException
from pathlib import Path
from datetime import datetime, timezone

from llama_index.vector_stores import PineconeVectorStore
from llama_index import OpenAIEmbedding, StorageContext, VectorStoreIndex, ServiceContext, Document
from llama_index.readers.file.base import DEFAULT_FILE_READER_CLS  # uses appropriate readers
from llama_index.llms import OpenAI
from llama_index.langchain_helpers.text_splitter import TokenTextSplitter
from llama_index.node_parser import SimpleNodeParser

from keboola.component.base import ComponentBase
from keboola.component.exceptions import UserException

KEY_GROUP_AUTHENTICATION = "authentication"
KEY_GROUP_INDEX_OPTIONS = "index_options"
KEY_GROUP_SOURCE_SETTINGS = "source_settings"

KEY_OPENAI_API_KEY = "#openai_api_key"
KEY_PINECONE_API_KEY = "#pinecone_api_key"
KEY_PINECONE_ENVIRONMENT = "pinecone_environment"
KEY_INDEX_NAME = "name"
KEY_DIMENSION = "dimension"
KEY_METRIC = "metric"
KEY_CREATE_NEW = "create_new"
KEY_LATEST_FILES = "latest_files"

REQUIRED_PARAMETERS = [KEY_GROUP_AUTHENTICATION, KEY_GROUP_INDEX_OPTIONS, KEY_GROUP_SOURCE_SETTINGS]


class Component(ComponentBase):
    def __init__(self):
        super().__init__()
        self.documents = []
        os.environ['TRANSFORMERS_CACHE'] = os.path.join(self.data_folder_path, "cache")
        self.runtime = datetime.now(timezone.utc)
        self.supported_suffix = list(DEFAULT_FILE_READER_CLS.keys())

    def run(self):
        logging.info("Starting Pinecone writer")
        params = self.configuration.parameters

        authentication = params.get(KEY_GROUP_AUTHENTICATION)
        index_options = params.get(KEY_GROUP_INDEX_OPTIONS)
        source_settings = params.get(KEY_GROUP_SOURCE_SETTINGS)

        openai_api_key = authentication.get(KEY_OPENAI_API_KEY)
        pinecone_api_key = authentication.get(KEY_PINECONE_API_KEY)
        environment = authentication.get(KEY_PINECONE_ENVIRONMENT)

        index_name = index_options.get(KEY_INDEX_NAME)
        dimension = index_options.get(KEY_DIMENSION)
        metric = index_options.get(KEY_METRIC)
        create_new = index_options.get(KEY_CREATE_NEW)

        only_latest_files = source_settings.get(KEY_LATEST_FILES)

        last_runtime = self.get_state_file().get("last_runtime", "2020-01-01 00:00:00.000000+0000")
        last_runtime = datetime.strptime(last_runtime, '%Y-%m-%d %H:%M:%S.%f%z')
        logging.info(f"last_runtime is: {last_runtime}")

        self._init_services(openai_api_key)

        pinecone.init(
            api_key=pinecone_api_key,
            environment=environment,
        )

        active_indexes = pinecone.list_indexes()
        if index_name not in active_indexes:
            if create_new:
                try:
                    pinecone.create_index(index_name, dimension=dimension, metric=metric)
                except PineconeApiException as e:
                    raise UserException(e)
            else:
                raise UserException(f"You have selected {index_name} as a Pinecone Index name, but that index "
                                    f"is not available in your Pinecone.")

        pinecone_index = pinecone.Index(index_name)

        vector_store = PineconeVectorStore(pinecone_index=pinecone_index, insert_kwargs={"show_progress": False})
        storage_context = StorageContext.from_defaults(vector_store=vector_store)

        index = VectorStoreIndex.from_documents(documents=[],
                                                storage_context=storage_context,
                                                service_context=self.service_context)

        logging.info("Deleting existing records from Pinecone for fresh files.")
        for file in self.get_input_files_definitions(only_latest_files=only_latest_files):
            if not file.full_name.endswith(".manifest"):
                if (file.created is not None) and (file.created > last_runtime) or file.created is None:
                    index.delete_ref_doc(file.name)
                    logging.debug(f"{file.name} deleted from Pinecone db.")

                    file_suffix = os.path.splitext(file.full_path)[1]
                    if file_suffix in self.supported_suffix:
                        reader_cls = DEFAULT_FILE_READER_CLS[file_suffix]
                        reader = reader_cls()
                        docs = reader.load_data(Path(file.full_path))  # extra_info=metadata
                        for doc in docs:
                            doc.id_ = file.name
                            self.documents.append(doc)
                    else:
                        text = self._read_file_as_string(file.full_path)
                        self.documents.append(Document(text=text, doc_id=file.name))

        if not self.documents:
            logging.warning(f"There are no documents to process for last_runtime: {last_runtime}.")
        else:
            logging.info("Pushing documents to Pinecone.")
            for document in self.documents:
                index.update_ref_doc(document)
                logging.debug(f"Document {document.doc_id} uploaded to Pinecone.")

        self.write_state_file({"last_runtime": str(self.runtime)})
        logging.info("Pinecone writer finished.")

    @staticmethod
    def _read_file_as_string(file_path):
        with open(file_path, "r", encoding="utf-8") as file:
            return file.read()

    def _init_services(self, openai_api_key):
        openai.api_key = openai_api_key

        llm = OpenAI(model="gpt-3.5-turbo", temperature=0, max_tokens=256)
        text_splitter = TokenTextSplitter(separator=" ", chunk_size=1024, chunk_overlap=128)
        embed_model = OpenAIEmbedding(model="text-embedding-ada-002", embed_batch_size=100)

        self.node_parser = SimpleNodeParser(
            text_splitter=text_splitter
        )
        self.service_context = ServiceContext.from_defaults(
            llm=llm, embed_model=embed_model, node_parser=self.node_parser
        )


"""
        Main entrypoint
"""
if __name__ == "__main__":
    try:
        comp = Component()
        comp.run()
    except UserException as exc:
        logging.exception(exc)
        exit(1)
    except Exception as exc:
        logging.exception(exc)
        exit(2)
