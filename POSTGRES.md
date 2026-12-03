# Running ExamSync on PostgreSQL

1. Install PostgreSQL 16 or newer from https://www.postgresql.org/download/ (include pgAdmin). Remember the `postgres` password; keep port 5432.
2. Open pgAdmin, expand Servers, enter the password, right-click Databases > Create > Database, name it `examsync`.
3. In the project folder run `pip install -r requirements.txt`.
4. Copy `.env.example` to `.env` and set:
   `DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/examsync`
   In the password write `@` as `%40`, `#` as `%23`, `/` as `%2F`, `:` as `%3A`.
5. Run `python run.py`. Tables are created and the dataset is loaded on first start.
6. View data: pgAdmin > examsync > Schemas > public > Tables > right-click > View/Edit Data. SQL: right-click examsync > Query Tool.

```sql
SELECT department, COUNT(*) FROM students GROUP BY department;

SELECT x->>'student_id' AS student, x->>'room_id' AS room, x->>'seat_id' AS seat
FROM schedules, json_array_elements(data::json->'seating') x
WHERE schedules.id = (SELECT MAX(id) FROM schedules WHERE inst = 1)
LIMIT 20;
```

Existing SQLite edits are not copied: export CSVs from Data first, then import them. Leave `DATABASE_URL` blank to go back to SQLite.
