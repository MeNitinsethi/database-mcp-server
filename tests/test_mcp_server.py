import io, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.mcp_server import DatabaseTools, MCPServer, ToolError, create_sample_db

class TestDatabaseMCP(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        db = create_sample_db(os.path.join(self.tmp.name, "shop.db"))
        self.tools = DatabaseTools(db); self.server = MCPServer(self.tools)
    def tearDown(self): self.tmp.cleanup()
    def call(self, name, args):
        r = self.server.handle({"jsonrpc":"2.0","id":1,"method":"tools/call",
                                "params":{"name":name,"arguments":args}})
        return r["result"]
    def test_initialize_and_list(self):
        r = self.server.handle({"jsonrpc":"2.0","id":1,"method":"initialize"})
        self.assertEqual(r["result"]["serverInfo"]["name"], "database-mcp-server")
        r = self.server.handle({"jsonrpc":"2.0","id":2,"method":"tools/list"})
        self.assertEqual(len(r["result"]["tools"]), 3)
    def test_list_and_describe(self):
        names = [t["name"] for t in self.tools.list_tables()["tables"]]
        self.assertEqual(names, ["customers", "orders"])
        cols = self.tools.describe_table("orders")["columns"]
        self.assertEqual(cols[0]["name"], "id"); self.assertTrue(cols[0]["primary_key"])
    def test_describe_rejects_injection_and_missing(self):
        with self.assertRaises(ToolError): self.tools.describe_table("orders; DROP TABLE orders")
        with self.assertRaises(ToolError): self.tools.describe_table("nope")
    def test_readonly_query_with_params(self):
        out = self.tools.query("SELECT name FROM customers WHERE city=? ORDER BY name", ["Pune"])
        self.assertEqual([r["name"] for r in out["rows"]], ["Asha", "Meera"])
    def test_write_and_multistatement_blocked(self):
        for sql in ["DELETE FROM customers", "UPDATE customers SET city='X'",
                    "SELECT 1; DROP TABLE customers", "PRAGMA table_info(customers)"]:
            with self.assertRaises(ToolError): self.tools.query(sql)
    def test_row_cap_and_truncation(self):
        out = self.tools.query("SELECT * FROM orders", max_rows=2)
        self.assertEqual(out["row_count"], 2); self.assertTrue(out["truncated"])
    def test_unknown_method_and_tool(self):
        r = self.server.handle({"jsonrpc":"2.0","id":9,"method":"bogus"})
        self.assertEqual(r["error"]["code"], -32601)
        self.assertTrue(self.call("bogus", {})["isError"])
    def test_blocked_query_returns_tool_error_not_crash(self):
        result = self.call("query", {"sql": "DELETE FROM customers"})
        self.assertTrue(result["isError"])
        self.assertEqual(self.tools.query("SELECT COUNT(*) AS n FROM customers")["rows"][0]["n"], 3)
    def test_stdio_roundtrip(self):
        inp = io.StringIO(json.dumps({"jsonrpc":"2.0","id":1,"method":"ping"}) + "\nnot json\n")
        out = io.StringIO(); self.server.serve_stdio(inp, out)
        lines = [json.loads(x) for x in out.getvalue().splitlines()]
        self.assertEqual(lines[0]["result"], {}); self.assertEqual(lines[1]["error"]["code"], -32700)

if __name__ == "__main__": unittest.main()
