# Upserting Data in BigQuery

## Background

BigQuery [supports primary keys](https://docs.cloud.google.com/bigquery/docs/primary-foreign-keys) for query optimization, but doesn’t enforce primary key constraints. This means that if you insert a record into BigQuery, then insert the same record, or insert an updated version of it, BigQuery won’t stop you. This can make it easy for duplicate rows to accidentally end up in datasets, which can decrease the accuracy of data analysis insights, so it's important to avoid unintentional duplicates in data workflows.

An upsert is a common database technique, which creates a record if it doesn’t already exist, or updates the record if it does exist, avoiding the creation of a duplicate. A common way to do this in BigQuery is to first load records into a staging table, then perform a SQL MERGE command to create or update the matching records in the target table.

## Demo

The [repository](https://github.com/CyberOtters/bigquery-upsert-csv) for this demo contains a Python script that upserts data into BigQuery from CSV files, which is a practical way to load data into BigQuery efficiently, while maintaining data integrity by avoiding duplicates. The script also manages altering BigQuery tables to add new columns for columns that are added to CSV files, using BigQuery’s [schema auto-detection](https://docs.cloud.google.com/bigquery/docs/schema-detect) to infer their types.

## Getting Started

To run the Python script, you’ll first need to authenticate with Google Cloud. You'll need to do this for both the user account and the application default credentials, which will be used by the BigQuery client library.

```
gcloud auth login
gcloud auth application-default login
```

You’ll then need to select a GCP project to use:

```
gcloud config set project YOUR_PROJECT_ID
```

The gcloud project must also have the necessary APIs enabled.

```
gcloud services enable bigquery.googleapis.com
```

You can then install the required dependencies and run the Python script. It's recommended to use a virtual environment:

```
python -m venv .venv
source .venv/bin/activate  # On Windows use `.venv\Scripts\activate`
pip install -r requirements.txt
python upsert_csv.py
```
