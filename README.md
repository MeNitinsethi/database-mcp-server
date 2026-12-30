# Database MCP Server — Safe Read-Only Tools for AI Assistants

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/MeNitinsethi/database-mcp-server/blob/main/notebook.ipynb)

## The layman story
An AI assistant is smart but blind: it cannot see your company database. MCP
(Model Context Protocol) is like giving it a labelled toolbox and a rulebook —
"here are the tools you may use, here is how to ask, and here is what you may
never do." This project builds that toolbox for a SQLite database: the
assistant can list tables, inspect columns, and run read-only questions, but
it physically cannot delete, update, or drop anything.

**Why it is used:** letting an LLM write raw SQL against production data is
risky. A guarded tool layer gives the convenience (natural-language analytics,
support lookups, report drafting) with seatbelts: one statement only,
SELECT/WITH only, keyword blocklist, row caps, bound parameters, runaway
query abort, and a read-only file connection.

**Where else it is usable:** internal analytics copilots, customer-support
lookup tools, data-quality audits, teaching SQL, and as the template for
wrapping any internal API as MCP tools.

**How Nitin can explain he worked on it:** "I implemented an MCP-style
JSON-RPC 2.0 server over stdio — initialize, tools/list, tools/call — exposing
list_tables, describe_table and a guarded query tool over SQLite. The safety
design is the point: read-only connection, single SELECT statement, forbidden
keyword checks, parameter binding, a 1,000-row hard cap, and a progress
handler that aborts runaway queries. Errors come back as tool errors so the
assistant can recover instead of crashing."

## Architecture
```
AI client --JSON-RPC lines--> MCPServer.handle / serve_stdio
                              -> DatabaseTools (sqlite3, mode=ro)
                                 list_tables | describe_table | query (guarded)
```
- `src/mcp_server.py` — server, tools, safety guards, sample DB builder.
- `src/demo.py` — six requests including one blocked DELETE.
- `tests/` — 9 tests. `notebook.ipynb` — explained walkthrough.

## Run it
```bash
pip install -r requirements.txt
python -m src.demo
python -m unittest discover -s tests -v
# Real stdio mode (point an MCP client at this, with your DB path):
python -c "from src.mcp_server import *; MCPServer(DatabaseTools('shop.db')).serve_stdio()"
```

## Credit
Inspiration: Instagram @jaggs.hq "30 AI Projects" list (reference only).
All code here is original; no third-party code was copied.
