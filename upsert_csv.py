import bigframes.pandas as bpd
from google.cloud import bigquery
from google.cloud.bigquery.table import TableConstraints, PrimaryKey
from google.api_core.exceptions import NotFound, Conflict
import csv


client = bigquery.Client()

PROJECT = client.project
TARGET_DATASET_ID = f"{PROJECT}.ecommerce_demo"
STAGING_DATASET_ID = f"{PROJECT}.ecommerce_demo_staging"


def create_dataset(dataset_id: str):
    """
    Creates a BigQuery dataset with the specified ID.
     - dataset_id: ID of the dataset to create
    """
    dataset = bigquery.Dataset(dataset_id)

    try:
        client.create_dataset(dataset)
        print(f"Created dataset {dataset_id}.")
    except Conflict as e:
        if "Already Exists" in str(e):
            print(f"Dataset {dataset_id} already exists.")
        else:
            raise e


def delete_dataset(dataset_id: str):
    """
    Deletes a BigQuery dataset with the specified ID.
     - dataset_id: ID of the dataset to delete
    """
    try:
        client.delete_dataset(dataset_id, delete_contents=True)
        print(f"Deleted dataset {dataset_id}.")
    except NotFound as e:
        print(f"Dataset {dataset_id} not found. Nothing to delete.")


def create_table(
    table_id: str,
    schema: list[bigquery.SchemaField],
    primary_key: str,
):
    """
    Creates a BigQuery table with the specified schema and primary key.
     - table_id: Full table ID in the format 'project.dataset.table'
     - schema: List of bigquery.SchemaField objects defining the table schema
     - primary_key: Name of the column to use as the primary key
    """
    table = bigquery.Table(
        table_id,
        schema=[
            bigquery.SchemaField(
                field.name,
                field.field_type,
                mode="REQUIRED" if field.name == primary_key else field.mode,
            )
            for field in schema
        ],
    )

    # Define primary key
    table.table_constraints = TableConstraints(
        primary_key=PrimaryKey(columns=[primary_key]),
        foreign_keys=None,  # For simplicity, we are not defining foreign keys in this example
    )

    client.create_table(table)
    print(f"Created table {table_id}.")


def load_csv_to_staging(table_name: str, csv_path: str):
    """
    Loads a CSV file into a BigQuery staging table.
     - table_name: Name of the staging table
     - csv_path: Path to the CSV file
    """
    staging_table_id = f"{STAGING_DATASET_ID}.{table_name}"
    # open in binary mode for load_table_from_file
    with open(csv_path, "rb") as f:
        load_job = client.load_table_from_file(
            file_obj=f,
            destination=staging_table_id,
            job_config=bigquery.LoadJobConfig(
                source_format=bigquery.SourceFormat.CSV,
                skip_leading_rows=1,  # skip header row
                autodetect=True,  # let BigQuery infer schema from CSV
                write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,  # overwrite staging table each time
            ),
        )

        load_job.result()  # wait for load to finish
        print(f"Loaded {load_job.output_rows} rows into {staging_table_id}.")


def merge_staging_to_target(table_name: str, primary_key: str, csv_path: str):
    """
    Merges data from a staging table into the target table.
     - table_name: Name of the table
     - primary_key: Name of the primary key column
     - csv_path: Path to the CSV file
    """
    staging_table_id = f"{STAGING_DATASET_ID}.{table_name}"
    target_table_id = f"{TARGET_DATASET_ID}.{table_name}"

    # Check if target table exists.
    # If it does, check for new columns in staging and add them to target if needed.
    # If not, create it with auto-detected schema from the staging table and (unenforced) primary key constraint.
    try:
        client.get_table(target_table_id)
        # columns in staging but not in target
        new_cols: bpd.DataFrame = client.query(
            f"""
            SELECT column_name, data_type
            FROM `{STAGING_DATASET_ID}.INFORMATION_SCHEMA.COLUMNS`
            WHERE table_name = '{table_name}' AND column_name NOT IN (
                SELECT column_name
                FROM `{TARGET_DATASET_ID}.INFORMATION_SCHEMA.COLUMNS`
                WHERE table_name = '{table_name}'
            )
            """
        ).to_dataframe()

        if not new_cols.empty:
            print(f"New columns to add to {target_table_id}:")
            print(new_cols)
            for _, row in new_cols.iterrows():
                alter_sql = f"""
                    ALTER TABLE `{target_table_id}`
                    ADD COLUMN {row['column_name']} {row['data_type']}
                    """
                print(alter_sql)
                client.query(alter_sql).result()
                print(f"Added column {row['column_name']} to {target_table_id}.")

    except NotFound as e:
        staging_table = client.get_table(staging_table_id)
        print(f"Target table {target_table_id} not found. Creating it.")
        create_table(target_table_id, staging_table.schema, primary_key)

    with open(csv_path, "r", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames

        # Then merge into target
        merge_sql = f"""
            MERGE `{target_table_id}` T
            USING `{staging_table_id}` S
            ON T.{primary_key} = S.{primary_key}
            WHEN MATCHED THEN
                UPDATE SET {', '.join([f"T.{field} = S.{field}" for field in fieldnames if field != primary_key])}
            WHEN NOT MATCHED THEN
                INSERT ({', '.join(fieldnames)})
                VALUES ({', '.join([f"S.{field}" for field in fieldnames])})
        """
        print(merge_sql)
        query_job = client.query(merge_sql)
        query_job.result()

        print(f"Merged data into {target_table_id}.")


def upsert_csv(table_name: str, primary_key: str, csv_path: str):
    """
    Upserts data from a CSV file into a BigQuery table.
     - table_name: Name of the table
     - primary_key: Name of the primary key column
     - csv_path: Path to the CSV file
    """
    load_csv_to_staging(table_name, csv_path)
    merge_staging_to_target(table_name, primary_key, csv_path)


if __name__ == "__main__":
    create_dataset(STAGING_DATASET_ID)
    create_dataset(TARGET_DATASET_ID)
    upsert_csv("customers", "customer_id", "data/customers.csv")
    upsert_csv("products", "product_id", "data/products.csv")
    upsert_csv("orders", "order_id", "data/orders.csv")
    upsert_csv("order_items", "order_item_id", "data/order_items.csv")
    delete_dataset(STAGING_DATASET_ID)  # clean up staging dataset after we're done
