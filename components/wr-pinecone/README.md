kds-team.wr-pinecone
=============

Description

**Table of contents:**

[TOC]

Prerequisites
=============

 - **OpenAI API key** - which is used to create embeddings.
 - **Pinecone API key** - used for Pinecone authentication.

Configuration
=============

File Input Mapping
-------

In order to use this component, File Input Mapping must be set. Best practice is to use files that have a certain **TAG**. In our example, we will use `pinecone` tag.

In File Input Mapping window, Elasticsearch **Query** can be used. We can use query: `pinecone AND NOT tags: processed`. 

By doing this, the component will only load files that have `pinecone` tag and not having `processed` tag.

For this a **Processed Tag** must be set to `processed`.

Authentication
-------
 - `OpenAI API Key`
 - `Pinecone API Key`
 - `Pinecone Environment` - Environment to authenticate into Pinecone, for example: `us-east4-gcp`

Index Options
-------
 - `Index Name` - This is the name of the Pinecone index that will be used.
 - `Metric` - Select Index metric to be used from the dropdown menu.
 - `Dimension` - Then number representing vector dimension for Pinecone Index.
 - `Create new Index` - If enabled, a new Index will be automatically created if an index with defined name does not exist.

Source Files Settings
-------
 - `Only latest files` - If you select this option, only newest version of files are used in the component.


Supported File Types
=============

.txt
.json
.hwp
.pdf
.docx
.pptx
.jpg
.png
.jpeg
.mp3
.mp4
.csv
.epub
.md
.mbox
.ipynb

Development
-----------

If required, change local data folder (the `CUSTOM_FOLDER` placeholder) path to
your custom path in the `docker-compose.yml` file:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
    volumes:
      - ./:/code
      - ./CUSTOM_FOLDER:/data
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Clone this repository, init the workspace and run the component with following
command:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
git clone https://bitbucket.org/kds_consulting_team/kds-team.wr-pinecone/src/master/ kds_team.wr_pinecone
cd kds_team.wr_pinecone
docker-compose build
docker-compose run --rm dev
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Run the test suite and lint check using this command:

~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
docker-compose run --rm test
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Integration
===========

For information about deployment and integration with KBC, please refer to the
[deployment section of developers
documentation](https://developers.keboola.com/extend/component/deployment/)
