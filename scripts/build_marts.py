import sqlite3
import os

DB_PATH = os.path.join("data", "f1_fantasy.db")

SQL_PATHS = [
    os.path.join("sql", "create_value_marts.sql"),
    os.path.join("sql", "create_analytics_marts.sql"),
]


def main():

    with sqlite3.connect(DB_PATH) as con:
        for sql_path in SQL_PATHS:
            with open(sql_path, "r") as file:
                sql_script = file.read()

            con.executescript(sql_script)

            print(f"Marts created from {sql_path}")

    print("All marts created successfully.")


if __name__ == "__main__":
    main()