# sanitation
My utility scripts to clean files before making them public


## utilities

### qsf_cleaner.py

Removes unused questions, secrets, account info, emails, and similar from Qualtrics export files. 

`python qsf_cleaner.py original.qsf cleaned.qsf`

### qualtrics_column_dictionary.py

Creates a human-readable column dictionary from a Qualtrics CSV export. It reads the two header rows (variable names and question texts), infers a type for each column, and writes a CSV with columns: `column_name, header_text, inferred_type, description`.

Usage:

`python qualtrics_column_dictionary.py --input results.csv --output dictionary.csv`

