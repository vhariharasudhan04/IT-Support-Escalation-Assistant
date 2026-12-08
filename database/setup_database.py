import os
import oracledb
from dotenv import load_dotenv

load_dotenv()

TABLE = "IT_ESCALATION_EMBEDDINGS"

with oracledb.connect(
    user=os.environ["IAT_IT_USER"],
    password=os.environ["IAT_IT_PASSWORD"],
    dsn=os.environ["IAT_IT_DSN"],
) as connection:

    with connection.cursor() as cursor:

        # Verify database connection
        cursor.execute("SELECT USER, SYS_CONTEXT('USERENV', 'CON_NAME') FROM dual")
        user, container = cursor.fetchone()

        print("Connected user:", user)
        print("Container:", container)

        if user != "IT_SUPPORT_APP" or container != "FREEPDB1":
            raise RuntimeError("Incorrect database connection.")

        # Check whether table exists
        cursor.execute(
            "SELECT COUNT(*) FROM user_tables WHERE table_name = :table_name",
            table_name=TABLE
        )

        exists = cursor.fetchone()[0] > 0

        if exists:
            print("Table already exists:", TABLE)
        else:
            cursor.execute("""
                CREATE TABLE IT_ESCALATION_EMBEDDINGS (
                    id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    text CLOB NOT NULL,
                    preserved_original_text CLOB,
                    embedding VECTOR(1024, FLOAT32) NOT NULL,
                    metadata CLOB NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    CONSTRAINT ite_metadata_json CHECK (metadata IS JSON)
                )
            """)

            print("Table created successfully:", TABLE)

        cursor.execute("SELECT COUNT(*) FROM IT_ESCALATION_EMBEDDINGS")
        print("Stored rows:", cursor.fetchone()[0])