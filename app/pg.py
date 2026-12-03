"""PostgreSQL adapter: gives psycopg the same small interface the app uses with SQLite."""


class Row(dict):
    """Readable by column name or position, like sqlite3.Row."""
    def __getitem__(self, key):
        return list(self.values())[key] if isinstance(key, int) else super().__getitem__(key)


def row_factory(cursor):
    names = [c.name for c in cursor.description or []]
    return lambda values: Row(zip(names, values))


class Connection:
    def __init__(self, url):
        import psycopg
        self.raw = psycopg.connect(url, row_factory=row_factory)

    def execute(self, sql, params=()):
        return self.raw.execute(sql.replace("?", "%s"), tuple(params))

    def commit(self):
        self.raw.commit()

    def rollback(self):
        self.raw.rollback()

    def close(self):
        self.raw.close()

    def __enter__(self):
        return self

    def __exit__(self, kind, *rest):
        self.rollback() if kind else self.commit()
