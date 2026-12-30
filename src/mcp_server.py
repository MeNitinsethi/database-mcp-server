"""MCP-style JSON-RPC 2.0 server over stdio exposing safe SQLite tools.

Original implementation of the Model Context Protocol *shape* (initialize,
tools/list, tools/call) so an AI assistant can inspect a database read-only.
Safety: SELECT/WITH only, one statement, keyword blocklist, row cap,
bound parameters, and a query timeout via sqlite progress handler.
"""
from __future__ import annotations
import json, re, sqlite3, sys

MAX_ROWS_CAP = 1000
FORBIDDEN = re.compile(r"\b(insert|update|delete|drop|alter|create|replace|"
                       r"attach|detach|pragma|vacuum|reindex|truncate|grant)\b", re.I)


class ToolError(Exception):
    pass


class DatabaseTools:
    def __init__(self, db_path=":memory:"):
        # uri mode=ro for real files; in-memory needs a normal connection
        if db_path == ":memory:":
            self.conn = sqlite3.connect(db_path)
        else:
            self.conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        self.conn.row_factory = sqlite3.Row

    def list_tables(self):
        rows = self.conn.execute(
            "SELECT name, type FROM sqlite_master WHERE type IN ('table','view') "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
        return {"tables": [dict(r) for r in rows]}

    def describe_table(self, table: str):
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", table or ""):
            raise ToolError(f"invalid table name: {table!r}")
        cols = self.conn.execute(f"PRAGMA table_info({table})").fetchall()
        if not cols:
            raise ToolError(f"table not found: {table}")
        return {"table": table, "columns": [
            {"name": c["name"], "type": c["type"], "not_null": bool(c["notnull"]),
             "primary_key": bool(c["pk"])} for c in cols]}

    def query(self, sql: str, params=None, max_rows=100):
        if not isinstance(sql, str) or not sql.strip():
            raise ToolError("sql must be a non-empty string")
        cleaned = sql.strip().rstrip(";").strip()
        if ";" in cleaned:
            raise ToolError("only one statement is allowed")
        if not re.match(r"(?is)^(select|with)\b", cleaned):
            raise ToolError("only SELECT / WITH read-only queries are allowed")
        if FORBIDDEN.search(cleaned):
            raise ToolError("forbidden keyword in query")
        max_rows = max(1, min(int(max_rows), MAX_ROWS_CAP))
        # Abort runaway queries: progress handler fires every 10k VM steps.
        steps = {"n": 0}
        def guard():
            steps["n"] += 1
            return 1 if steps["n"] > 200 else 0
        self.conn.set_progress_handler(guard, 10000)
        try:
            cur = self.conn.execute(cleaned, list(params or []))
            rows = cur.fetchmany(max_rows + 1)
        except sqlite3.Error as exc:
            raise ToolError(f"query failed: {exc}") from exc
        finally:
            self.conn.set_progress_handler(None, 0)
        truncated = len(rows) > max_rows
        return {"columns": [d[0] for d in cur.description or []],
                "rows": [dict(r) for r in rows[:max_rows]],
                "row_count": min(len(rows), max_rows), "truncated": truncated}


TOOLS = [
    {"name": "list_tables", "description": "List tables and views in the database.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "describe_table", "description": "Describe columns of one table.",
     "inputSchema": {"type": "object", "properties": {"table": {"type": "string"}},
                     "required": ["table"]}},
    {"name": "query", "description": "Run one read-only SELECT query with a row cap.",
     "inputSchema": {"type": "object", "properties": {
         "sql": {"type": "string"}, "params": {"type": "array"},
         "max_rows": {"type": "integer"}}, "required": ["sql"]}},
]


class MCPServer:
    def __init__(self, tools: DatabaseTools):
        self.tools = tools

    def handle(self, request: dict) -> dict | None:
        method, req_id = request.get("method"), request.get("id")
        params = request.get("params") or {}
        try:
            if method == "initialize":
                result = {"protocolVersion": "2024-11-05",
                          "capabilities": {"tools": {}},
                          "serverInfo": {"name": "database-mcp-server", "version": "1.0.0"}}
            elif method == "notifications/initialized":
                return None  # notification: no response
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                result = {"content": [{"type": "text",
                          "text": json.dumps(self._call(params), default=str)}],
                          "isError": False}
            else:
                return self._error(req_id, -32601, f"method not found: {method}")
        except ToolError as exc:
            result = {"content": [{"type": "text", "text": str(exc)}], "isError": True}
        except Exception as exc:  # keep the server alive on bad input
            return self._error(req_id, -32603, f"internal error: {exc}")
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    def _call(self, params):
        name, args = params.get("name"), params.get("arguments") or {}
        if name == "list_tables": return self.tools.list_tables()
        if name == "describe_table": return self.tools.describe_table(args.get("table", ""))
        if name == "query":
            return self.tools.query(args.get("sql", ""), args.get("params"),
                                    args.get("max_rows", 100))
        raise ToolError(f"unknown tool: {name}")

    @staticmethod
    def _error(req_id, code, message):
        return {"jsonrpc": "2.0", "id": req_id,
                "error": {"code": code, "message": message}}

    def serve_stdio(self, stdin=None, stdout=None):
        stdin, stdout = stdin or sys.stdin, stdout or sys.stdout
        for line in stdin:
            line = line.strip()
            if not line: continue
            try:
                request = json.loads(line)
            except json.JSONDecodeError:
                response = self._error(None, -32700, "parse error")
            else:
                response = self.handle(request)
            if response is not None:
                stdout.write(json.dumps(response) + "\n"); stdout.flush()


def create_sample_db(path=":memory:"):
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT NOT NULL, city TEXT);
        CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER,
                             product TEXT, amount REAL);
        INSERT INTO customers VALUES (1,'Asha','Pune'),(2,'Ravi','Delhi'),(3,'Meera','Pune');
        INSERT INTO orders VALUES (1,1,'Notebook',499.0),(2,1,'Course',1499.0),
                                  (3,2,'Notebook',499.0),(4,3,'Workshop',2999.0);
    """)
    conn.commit(); conn.close()
    return path
