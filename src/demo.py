import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.mcp_server import DatabaseTools, MCPServer, create_sample_db

def main():
    with tempfile.TemporaryDirectory() as tmp:
        db = create_sample_db(os.path.join(tmp, "shop.db"))
        server = MCPServer(DatabaseTools(db))
        requests = [
            {"jsonrpc":"2.0","id":1,"method":"initialize","params":{}},
            {"jsonrpc":"2.0","id":2,"method":"tools/list"},
            {"jsonrpc":"2.0","id":3,"method":"tools/call","params":
                {"name":"list_tables","arguments":{}}},
            {"jsonrpc":"2.0","id":4,"method":"tools/call","params":
                {"name":"describe_table","arguments":{"table":"orders"}}},
            {"jsonrpc":"2.0","id":5,"method":"tools/call","params":
                {"name":"query","arguments":{"sql":
                 "SELECT city, COUNT(*) AS n FROM customers GROUP BY city ORDER BY city"}}},
            {"jsonrpc":"2.0","id":6,"method":"tools/call","params":
                {"name":"query","arguments":{"sql":"DELETE FROM customers"}}},
        ]
        for req in requests:
            print("->", req["method"], req.get("params", {}).get("name", ""))
            print(json.dumps(server.handle(req), indent=1)[:600])

if __name__ == "__main__":
    main()
