package manifest

import (
	"encoding/json"
	"os"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"

	"github.com/keboola/processor-split-table/internal/pkg/kbc"
)

type testData struct {
	comment          string
	input            string
	columns          []string
	hasColumns       bool
	hasSchema        bool
	newColumns       []string
	newSchemaColumns []string
	addTypes         bool
	enclosure        byte
	delimiter        byte
	newState         map[string]any
}

func TestGetSet(t *testing.T) {
	t.Parallel()

	for _, testData := range getTestData() {
		t.Run(testData.comment, func(t *testing.T) {
			t.Parallel()

			// Create temp dir
			tempDir := t.TempDir()

			// Create test manifest.json
			manifestPath := tempDir + "/manifest.json"
			if testData.input != "" {
				require.NoError(t, os.WriteFile(manifestPath, []byte(testData.input), kbc.NewFilePermissions))
			}

			// Check expected columns
			manifest, err := LoadManifest(manifestPath)
			require.NoError(t, err)
			assert.Equal(t, testData.columns, manifest.Columns())
			assert.Equal(t, testData.hasColumns, manifest.HasColumns())
			assert.Equal(t, testData.hasSchema, manifest.HasSchema())

			// Set different columns
			if testData.newColumns != nil {
				manifest.SetColumns(testData.newColumns)
				assert.True(t, manifest.HasColumns())
				assert.Equal(t, testData.newColumns, manifest.Columns())
			}

			// Set different schema
			if testData.newSchemaColumns != nil {
				manifest.SetSchemaColumns(testData.newSchemaColumns, testData.addTypes)
				assert.True(t, manifest.HasSchema())
			}

			// Write to file
			require.NoError(t, manifest.WriteTo(manifestPath))

			// Load stored content
			content, err := os.ReadFile(manifestPath)
			require.NoError(t, err)

			// Parse JSON
			var parsedContent map[string]any
			require.NoError(t, json.Unmarshal(content, &parsedContent))

			// New columns are stored in the manifest file
			assert.Equal(t, testData.newState, parsedContent)
		})
	}
}

func getTestData() []testData {
	return []testData{
		{
			comment:    "file not exists",
			input:      "",
			columns:    nil,
			hasColumns: false,
			hasSchema:  false,
			enclosure:  '"',
			delimiter:  ',',
			addTypes:   true,
			newColumns: []string{"1", "2", "3"},
			newState: map[string]any{
				"columns": []any{"1", "2", "3"},
			},
		},
		{
			comment:          "empty json",
			input:            "{}",
			columns:          nil,
			hasColumns:       false,
			hasSchema:        false,
			enclosure:        '"',
			delimiter:        ',',
			addTypes:         true,
			newColumns:       []string{"1", "2", "3"},
			newSchemaColumns: []string{"id"},
			newState: map[string]any{
				"columns": []any{"1", "2", "3"},
				"schema": []any{
					map[string]any{
						"name": "id",
						"data_type": map[string]any{
							"base": map[string]any{
								"type": "STRING",
							},
						},
					},
				},
			},
		},
		{
			comment:    "empty columns",
			input:      "{\"columns\": []}",
			columns:    make([]string, 0),
			hasColumns: false,
			enclosure:  '"',
			delimiter:  ',',
			addTypes:   true,
			newState: map[string]any{
				"columns": []any{},
			},
		},
		{
			comment:          "empty schema, set by setter",
			input:            "{\"schema\": []}",
			columns:          nil,
			hasColumns:       false,
			hasSchema:        false,
			enclosure:        '"',
			delimiter:        ',',
			addTypes:         true,
			newSchemaColumns: []string{"id"},
			newState: map[string]any{
				"schema": []any{
					map[string]any{
						"name": "id",
						"data_type": map[string]any{
							"base": map[string]any{
								"type": "STRING",
							},
						},
					},
				},
			},
		},
		{
			comment:          "empty schema, set by setter, optional data types",
			input:            "{\"schema\": []}",
			columns:          nil,
			hasColumns:       false,
			hasSchema:        false,
			enclosure:        '"',
			delimiter:        ',',
			addTypes:         false,
			newSchemaColumns: []string{"id"},
			newState: map[string]any{
				"schema": []any{
					map[string]any{
						"name": "id",
					},
				},
			},
		},
		{
			comment:    "columns defined, overwritten by setter",
			input:      "{\"columns\": [\"x\", \"y\", \"z\"]}",
			columns:    []string{"x", "y", "z"},
			hasColumns: true,
			hasSchema:  false,
			enclosure:  '"',
			delimiter:  ',',
			addTypes:   true,
			newColumns: []string{"1", "2", "3"},
			newState: map[string]any{
				"columns": []any{"1", "2", "3"},
			},
		},
		{
			comment:          "schema defined, overwritten by setter",
			input:            `{"schema": [{"name": "test", "data_type": {"base": {"type": "STRING"}}}]}`,
			columns:          nil,
			hasColumns:       false,
			hasSchema:        true,
			enclosure:        '"',
			delimiter:        ',',
			addTypes:         true,
			newSchemaColumns: []string{"id"},
			newState: map[string]any{
				"schema": []any{
					map[string]any{
						"name": "id",
						"data_type": map[string]any{
							"base": map[string]any{
								"type": "STRING",
							},
						},
					},
				},
			},
		},
		{
			comment:    "schema defined and preserved",
			input:      `{"schema": [{"name": "test", "data_type": {"base": {"type": "BOOLEAN", "unknown": "field"}, "unknown": "field"}, "unknown": "field"}]}`,
			columns:    nil,
			hasColumns: false,
			hasSchema:  true,
			enclosure:  '"',
			delimiter:  ',',
			addTypes:   false,
			newState: map[string]any{
				"schema": []any{
					map[string]any{
						"name": "test",
						"data_type": map[string]any{
							"base": map[string]any{
								"type":    "BOOLEAN",
								"unknown": "field",
							},
							"unknown": "field",
						},
						"unknown": "field",
					},
				},
			},
		},
		{
			comment:    "columns defined, overwritten by setter + original value preserved",
			input:      "{\"foo\": \"bar\", \"columns\": [\"x\", \"y\", \"z\"]}",
			columns:    []string{"x", "y", "z"},
			hasColumns: true,
			hasSchema:  false,
			enclosure:  '"',
			delimiter:  ',',
			addTypes:   true,
			newColumns: []string{"1", "2", "3"},
			// foo:bar from the original manifest is preserved and new columns are set
			newState: map[string]any{
				"foo":     "bar", // from original manifest
				"columns": []any{"1", "2", "3"},
			},
		},
		{
			comment:    "custom delimiter",
			input:      "{\"delimiter\": \"\\t\"}",
			columns:    nil,
			hasColumns: false,
			hasSchema:  false,
			enclosure:  '"',
			delimiter:  '\t',
			addTypes:   true,
			newColumns: []string{"1", "2", "3"},
			newState: map[string]any{
				"delimiter": "\t",
				"columns":   []any{"1", "2", "3"},
			},
		},
		{
			comment:    "custom enclosure",
			input:      "{\"enclosure\": \"'\"}",
			columns:    nil,
			hasColumns: false,
			hasSchema:  false,
			enclosure:  '"',
			delimiter:  '\t',
			addTypes:   true,
			newColumns: []string{"1", "2", "3"},
			newState: map[string]any{
				"enclosure": "'",
				"columns":   []any{"1", "2", "3"},
			},
		},
	}
}
