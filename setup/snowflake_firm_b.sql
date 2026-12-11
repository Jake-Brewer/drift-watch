-- Firm b's own Snowflake login: user, role, database and table. Run once, as ACCOUNTADMIN.
-- Made-up data only: the table is a copy of firm a's positions at the time you run this.
--
-- 1. Make the key pair; the private key never leaves firm b's folder:
--      openssl genrsa 2048 | openssl pkcs8 -topk8 -inform PEM -nocrypt \
--        -out ~/.config/advisor-desk/b/snowflake_key.p8
--      openssl rsa -in ~/.config/advisor-desk/b/snowflake_key.p8 -pubout \
--        | grep -v -- '-----' | tr -d '\n'
-- 2. Paste that one line over <PUBLIC KEY> below, then run the script.
-- 3. Write ~/.config/advisor-desk/b/snowflake.json (see connect.py) with
--    user ADVISOR_SVC_B, role ADVISOR_READER_B, key_file the path above and
--    positions_table ADVISOR_LAB_B.PUBLIC.POSITIONS.

CREATE DATABASE IF NOT EXISTS ADVISOR_LAB_B;
CREATE TABLE IF NOT EXISTS ADVISOR_LAB_B.PUBLIC.POSITIONS AS SELECT * FROM ADVISOR_LAB.PUBLIC.POSITIONS;
CREATE ROLE IF NOT EXISTS ADVISOR_READER_B;
GRANT USAGE ON WAREHOUSE ADVISOR_WH TO ROLE ADVISOR_READER_B;
GRANT USAGE ON DATABASE ADVISOR_LAB_B TO ROLE ADVISOR_READER_B;
GRANT USAGE ON SCHEMA ADVISOR_LAB_B.PUBLIC TO ROLE ADVISOR_READER_B;
GRANT SELECT ON TABLE ADVISOR_LAB_B.PUBLIC.POSITIONS TO ROLE ADVISOR_READER_B;
CREATE USER IF NOT EXISTS ADVISOR_SVC_B TYPE = SERVICE DEFAULT_ROLE = ADVISOR_READER_B DEFAULT_WAREHOUSE = ADVISOR_WH;
ALTER USER ADVISOR_SVC_B SET RSA_PUBLIC_KEY = $$<PUBLIC KEY>$$;
GRANT ROLE ADVISOR_READER_B TO USER ADVISOR_SVC_B;
