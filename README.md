# sanitation
My utility scripts to clean files before making them public


## utilities

### data_anonymization.py

Removes personally identifiable information (PII) from Qualtrics CSV exports. It replaces the id field with an anonymized placeholder id_code. If prescreen data is also provided, the id_code is consistent across both files. 

Usage:

`python data_anonymization.py --results-in raw_data.csv --results-out anonymous_data.csv --prescreen-in raw_prescreen.csv --prescreen-out anonymous_prescreen.csv`

### qsf_cleaner.py4

Removes unused questions, secrets, account info, emails, and similar from Qualtrics export files. 

Usage:

`python qsf_cleaner.py original.qsf cleaned.qsf`

### qualtrics_column_dictionary.py

Creates a human-readable column dictionary from a Qualtrics CSV export. It reads the two header rows (variable names and question texts), infers a type for each column, and writes a CSV with columns: `column_name, header_text, inferred_type, description`.

Usage:

`python qualtrics_column_dictionary.py --input results.csv --output dictionary.csv`

