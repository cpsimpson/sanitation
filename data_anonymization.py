import pandas as pd
import uuid
from io import StringIO
import argparse



def open_qualtrics_csv_as_dfs(filename, id_field='id'):
    # Create a DataFrame from the data portion, using the first header line (column names)
    df_results = pd.read_csv(filename)
    df_results_headers = df_results[0:2]
    df_results = df_results[2:]
    # Ensure id column is treated as string
    df_results[id_field] = df_results[id_field].astype(str)

    return df_results_headers, df_results

def open_csv_as_df(filename, id_field='id_code'):
    df = pd.read_csv(filename, skiprows=1)
    df[id_field] = df[id_field].astype(str)

    return df

def df_create_id_mapping(df):
    # Create a mapping: generate a new random UUID for each unique original id
    return {orig_id: str(uuid.uuid4()) for orig_id in df['id'].unique()}

def anonymize_qualtrics_results_csv(df_headers, df, id_mapping, output_file):
    # Replace the id columns using the mapping
    df['id'] = df['id'].map(id_mapping)

    # Write the anonymized df_results to a new CSV file,
    # writing the original header lines first, then the processed data without rewriting the header.
    with open(output_file, 'w', encoding='utf-8') as f:
        df_headers.to_csv(f, index=False)
        df.to_csv(f, index=False, header=False)


def anonymize_results_csv(df, id_mapping, output_file):
    # Load the prescreen CSV (and convert the id_code column to string)

    # Replace the id columns using the mapping
    df['id_code'] = df['id_code'].map(id_mapping)

    # Write the anonymized prescreen data to a new CSV file
    df.to_csv(output_file, index=False)


def main():
    parser = argparse.ArgumentParser(description='Anonymize Qualtrics results and optional prescreen CSVs.')
    parser.add_argument('--results-in', required=True, help='Path to input Qualtrics results CSV (coded).')
    parser.add_argument('--results-out', required=True, help='Path to write anonymized results CSV.')
    parser.add_argument('--prescreen-in', help='Optional path to input prescreen CSV.')
    parser.add_argument('--prescreen-out', help='Optional path to write anonymized prescreen CSV (required if --prescreen-in is set).')
    args = parser.parse_args()

    if (args.prescreen_in and not args.prescreen_out) or (args.prescreen_out and not args.prescreen_in):
        parser.error('Both --prescreen-in and --prescreen-out must be provided together if either is used.')

    # Process results
    data_headers, data = open_qualtrics_csv_as_dfs(args.results_in)
    id_mapping = df_create_id_mapping(data)
    anonymize_qualtrics_results_csv(data_headers, data, id_mapping, args.results_out)

    # Optionally process prescreen with same mapping
    if args.prescreen_in:
        prescreen_data = open_csv_as_df(args.prescreen_in)
        anonymize_results_csv(prescreen_data, id_mapping, args.prescreen_out)


if __name__ == '__main__':
    main()