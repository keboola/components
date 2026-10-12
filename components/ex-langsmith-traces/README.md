# LangSmith Trace Extractor

A comprehensive tool for extracting traces from LangSmith projects and outputting them as tables for analysis in Keboola.

## Features

- **Comprehensive feedback data extraction** with evaluator scores and corrections
- **Conversation analysis** with detailed tool call/result extraction
- **Rate limiting** with exponential backoff for API stability
- **Thread ID extraction** from multiple sources
- **Raw message extraction** as seen in LangSmith UI
- **Comprehensive metadata extraction**

## Package Structure

```
langsmith_trace_extractor/
├── __init__.py                    # Package initialization
├── main.py                        # Main entry point
├── core/                          # Core functionality
│   ├── __init__.py
│   └── extractor.py              # Main LangSmithTraceExtractor class
├── utils/                         # Utility modules
│   ├── __init__.py
│   ├── rate_limiter.py           # Rate limiting with exponential backoff
│   ├── json_utils.py             # Safe JSON serialization
│   └── validation.py             # Data validation and quality checks
├── extractors/                    # Data extraction modules
│   ├── __init__.py
│   ├── feedback.py               # Feedback and evaluator score extraction
│   ├── tools.py                  # Tool calls and results extraction
│   ├── conversation.py           # Conversation analysis
│   ├── messages.py               # Raw message extraction
│   └── metadata.py               # Extended metadata extraction
└── converters/                    # Data conversion modules
    ├── __init__.py
    └── table_converter.py        # Convert runs to table rows
```

## Usage

The package is designed to be used as a Keboola component:

```python
from langsmith_trace_extractor import LangSmithTraceExtractor
from keboola.component import CommonInterface

# Initialize with Keboola CommonInterface
ci = CommonInterface()
extractor = LangSmithTraceExtractor(ci)

# Extract and save traces
rows_extracted = extractor.extract_and_save_traces()
```

Or run directly:

```bash
python3 main.py
```

## Configuration

The extractor accepts the following configuration parameters:

- `#langchain_api_key`: LangChain API key (required)
- `project_names`: List of LangSmith project names to extract from
- `project_name`: Single project name (fallback if project_names not provided)
- `days_back`: Number of days back to query (default: 7)
- `limit_per_project`: Maximum runs per project (default: 50)
- `debug`: Enable debug logging (default: false)

### Rate Limiting Parameters

- `base_delay_seconds`: Base delay between requests (default: 5.0)
- `max_retries`: Maximum retry attempts (default: 8)
- `backoff_multiplier`: Exponential backoff multiplier (default: 2.5)
- `max_delay_seconds`: Maximum delay between retries (default: 120.0)

## Architecture

### Modular Design

The refactored architecture separates concerns into logical modules:

1. **Core**: Main extraction orchestration
2. **Utils**: Reusable utilities (rate limiting, JSON handling, validation)
3. **Extractors**: Specialized extraction logic for different data types
4. **Converters**: Data transformation and table conversion logic

### Rate Limiting

All API requests go through a centralized rate limiter that implements:
- Exponential backoff with jitter
- Configurable retry attempts
- Intelligent error detection (rate limit vs other errors)

### Data Validation

Comprehensive data validation ensures:
- Tool input/output validation
- Conversation parsing verification
- Token usage validation
- Computed performance metrics

## Migration from Single File

The original `langsmith_extractory.py` has been refactored into this modular structure while maintaining:
- All existing functionality
- Backward compatibility with configuration parameters
- Same output format and schema

## Development

To work with the package:

```bash
# Test imports
python3 -c "from langsmith_trace_extractor import LangSmithTraceExtractor; print('✅ Import successful')"

# Test individual modules
python3 -c "from langsmith_trace_extractor.utils.rate_limiter import RateLimiter; print('✅ Utils working')"
```