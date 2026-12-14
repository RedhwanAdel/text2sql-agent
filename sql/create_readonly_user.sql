USE AdventureWorks2019;
GO
-- Run in SQLCMD mode and provide Text2SqlReaderPassword from a secure source.
-- Never save a real password in this file or commit a substituted copy.
CREATE LOGIN text2sql_reader WITH PASSWORD = '$(Text2SqlReaderPassword)';
CREATE USER text2sql_reader FOR LOGIN text2sql_reader;
GO

-- Grant access only to the application schemas it needs. Remove any schemas
-- that should not be visible to the agent and add only required tables/schemas.
CREATE ROLE text2sql_reader_role;
GRANT SELECT ON SCHEMA::dbo TO text2sql_reader_role;
GRANT SELECT ON SCHEMA::HumanResources TO text2sql_reader_role;
GRANT SELECT ON SCHEMA::Person TO text2sql_reader_role;
GRANT SELECT ON SCHEMA::Production TO text2sql_reader_role;
GRANT SELECT ON SCHEMA::Purchasing TO text2sql_reader_role;
GRANT SELECT ON SCHEMA::Sales TO text2sql_reader_role;
ALTER ROLE text2sql_reader_role ADD MEMBER text2sql_reader;
GO
-- Defense in depth: the role has no write/execute grants and explicitly denies
-- common mutation and code-execution permissions.
DENY INSERT, UPDATE, DELETE, EXECUTE, ALTER TO text2sql_reader_role;
GO
