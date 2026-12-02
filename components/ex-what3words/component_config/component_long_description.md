This component uses the [what3words RESTful API](https://docs.what3words.com/api/v2/#overview) to translate [what3words](https://what3words.com/) addresses to coordinates and vice versa. 

To configure this extractor, you need to have 

- a working what3words **account**,
- a what3words [**API key**](https://docs.what3words.com/api/v2/#overview), and 
- a **table** with your data (containing either one column with addresses, or two columns with coordinates). 

Each translated address requires one API call.
