# Backend test database

Backend tests must use a dedicated PostgreSQL database whose name contains `test` as a
separate component. Set `ERP_TEST_DATABASE_URL` before running pytest; the test setup
rejects missing or non-test database names and rolls back database changes after each
test. The Alembic downgrade/upgrade test is restricted to that isolated database.

```powershell
$env:ERP_TEST_DATABASE_URL = "postgresql+asyncpg://<user>:<password>@localhost:5434/university_erp_test"
.\.venv\Scripts\python.exe -m pytest tests -q -p no:cacheprovider
```
