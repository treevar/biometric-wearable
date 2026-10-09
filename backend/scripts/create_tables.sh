#!/bin/bash
source ../.env
# Pulls db connection details from .env file
SQL_FILE="schema.sql"

# Check if the schema file exists
if [ ! -f "$SQL_FILE" ]; then
    echo "Error: Schema file '$SQL_FILE' not found!"
    exit 1
fi

echo "Connecting to PostgreSQL and executing $SQL_FILE..."

# Execute the SQL file using psql (-f flag)
PGPASSWORD="$WRISTLY_DATABASE_PASSWORD" psql -h "$WRISTLY_DATABASE_HOST" -p "$WRISTLY_DATABASE_PORT" -d "$WRISTLY_USER_DATA_DATABASE" -U "$WRISTLY_DATABASE_USER" -f "$SQL_FILE"

echo "Done!"