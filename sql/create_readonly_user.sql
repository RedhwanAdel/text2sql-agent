USE AdventureWorks2019;
GO
CREATE LOGIN text2sql_reader WITH PASSWORD = '$(Text2SqlReaderPassword)';
CREATE USER text2sql_reader FOR LOGIN text2sql_reader;
GO
ALTER ROLE db_datareader ADD MEMBER text2sql_reader;
GO
-- منع أي DDL/DML عرضي حتى لو تغيّر كود الوكيل لاحقاً (دفاع على مستوى القاعدة أيضاً)
DENY INSERT, UPDATE, DELETE, ALTER, CREATE TABLE TO text2sql_reader;
GO
