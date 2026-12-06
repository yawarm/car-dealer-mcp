# car-dealer-mcp

An **MCP server for a car dealership**, built on the [Automobile dataset](https://www.kaggle.com/datasets/tawfikelmetwally/automobile-dataset) (398 cars from 1970-1982). It lets an AI assistant such as Claude answer customer questions like *"Which cars use the least fuel?"*, *"Compare a Ford Pinto with a Toyota Corolla"* or *"Why should I buy a Datsun 280-ZX?"*.

Solution to the Append Consulting IT-consultant case (systemutvikling).

- Python 3.12 + the official [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) v2 (`MCPServer`, formerly `FastMCP`)
- 8 tools (3 required + 5 sales-oriented extras)
- Runs in Docker: `docker compose up`, Streamable HTTP on `http://localhost:8000/mcp`
- Every tool call is logged, so calls are visible in `docker compose logs`
- Extras: an [EDA notebook](eda/eda.ipynb) and a [Dev Container](.devcontainer/devcontainer.json)

## Tools

| Tool | What it does | Ask the assistant... |
| --- | --- | --- |
| `most_fuel_efficient(x)` | The *x* cars with the lowest fuel consumption (highest mpg), also in L/100 km | "Which 5 cars use the least fuel?" |
| `most_powerful(x)` | The *x* cars with the most horsepower | "Show me the 10 most powerful cars." |
| `origin_statistics()` | Count, share and average mpg, L/100 km, horsepower and weight per country of origin | "How do American, European and Japanese cars compare?" |
| `search_cars(origin, min_year, max_year, min_mpg, min_horsepower, cylinders, name_contains, limit)` | Filtered search, best mpg first | "Japanese cars from 1978 or later with at least 35 mpg?" |
| `car_details(name)` | Full specification of one car (name, optionally with year) | "Tell me about the Ford Pinto (1975)." |
| `compare_cars(name_a, name_b)` | Side-by-side comparison with a winner per attribute | "Ford Pinto or Toyota Corolla?" |
| `car_highlights(name)` | Selling points against the rest of the inventory, using percentiles | "Why should I buy a Datsun 280-ZX?" |
| `recommend_cars(priority, x)` | Recommendations for `economy`, `power`, `family` (or `practical`) and `classic` | "Recommend 3 family cars." |

`x` must be between 1 and 50. Unknown names return "did you mean" suggestions (`toyota corola` → *Toyota Corolla, Toyota Corona, ...*). When a model exists in several years, the newest is shown and the other years are listed.

**Data cleaning** (once, at startup): column names normalised; `horsepower` coerced to numbers and the 6 rows without it dropped (392 cars remain); origin mapped to USA / Europe / Japan; brand typos fixed (`chevroelt`, `chevy` → Chevrolet, `toyouta` → Toyota, `maxda` → Mazda, `vokswagen`, `vw` → Volkswagen); names title-cased; L/100 km = 235.21 / mpg.

## Quick start

Requires Docker with Compose.

```bash
git clone https://github.com/yawarm/car-dealer-mcp.git
cd car-dealer-mcp
docker compose up --build        # add -d to run in the background
```

The server listens on **http://localhost:8000/mcp**. The startup log shows `Loaded 392 cars ...`. Stop it with `docker compose down`.

To watch tool calls live during a demo:

```bash
docker compose logs -f
# ... INFO car-dealer: TOOL CALL compare_cars () {'name_a': 'Ford Pinto', 'name_b': 'Toyota Corolla'}
# ... INFO car-dealer: TOOL DONE compare_cars (1148 chars)
```

## Connecting an MCP client

**Claude Code**

1. Start the server first: `docker compose up -d`. Claude Code only connects to a server that is already running.
2. Register it:

   ```bash
   claude mcp add --transport http --scope user car-dealer http://localhost:8000/mcp
   ```

   `--scope user` makes the server available in Claude Code from any folder. Without it, the server is only registered for the folder you ran the command in.
3. Start `claude` and ask *"Which 5 cars use the least fuel?"*. Claude Code shows each tool call it makes to `car-dealer` in the conversation, and the call also appears in `docker compose logs -f`. Inside Claude Code, `/mcp` lists the server and its 8 tools.

To remove it again: `claude mcp remove --scope user car-dealer`.

## Demo client

A small scripted client in [`client/demo_client.py`](client/demo_client.py) runs on your machine (outside Docker), lists the tools and calls the 3 required tools plus some extras:

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
docker compose up -d
python client/demo_client.py                           # MCP_URL=... to point elsewhere
```

If the server is not running, it prints a short message telling you to start it.

## Running without Docker

```bash
pip install -r requirements.txt
python server/car_dealer_server.py                    # Streamable HTTP on 127.0.0.1:8000
MCP_TRANSPORT=stdio python server/car_dealer_server.py
```

| Variable | Default | Meaning |
| --- | --- | --- |
| `MCP_TRANSPORT` | `streamable-http` | `streamable-http` or `stdio` |
| `MCP_HOST` | `127.0.0.1` (`0.0.0.0` in Docker) | Bind address |
| `MCP_PORT` | `8000` | Port |

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

[`tests/test_tools.py`](tests/test_tools.py) checks the cleaning (392 cars, origins, brand typos), result counts and sort order, the L/100 km conversion, that origin shares sum to 100%, friendly errors for bad `x` and unknown names, the filters, and a round trip through an in-memory MCP client.

## Dev Container

Open the folder in VS Code and choose **Reopen in Container**. You get Python 3.12, all dev dependencies, the Python and Jupyter extensions, port 8000 forwarded, and access to the host's Docker (docker-outside-of-docker), so `docker compose up`, `pytest`, the demo client and the notebook all work inside the container.

The server container started by `docker compose up` runs on the host's Docker, not inside the dev container, so `localhost:8000` inside the dev container doesn't reach it. The dev container therefore sets `MCP_URL=http://host.docker.internal:8000/mcp`, which `client/demo_client.py` picks up automatically. On the host (outside the dev container) the client keeps using `http://localhost:8000/mcp`.

## Exploratory data analysis

[`eda/eda.ipynb`](eda/eda.ipynb) (saved with outputs) covers data quality (missing horsepower, brand typos, repeated model names), distributions, correlations (weight r = -0.83 and horsepower r = -0.78 against mpg), trends by model year (average mpg rises from 18 to 32 after the oil crises) and differences by origin, and ends with a table that ties each finding to a tool. It uses the server's own `load_cars()` from `server/cars_data.py`, so the numbers match the tools. Run it with `jupyter lab eda/eda.ipynb`.

## Architecture

```
MCP client (Claude Code / demo_client.py)
        │  Streamable HTTP  POST http://localhost:8000/mcp   (or stdio)
        ▼
car-dealer MCP server (Python, MCPServer, in Docker as non-root user)
        │  8 tools, every call logged to stderr
        ▼
pandas DataFrame (loaded and cleaned once at startup)
        ▲
data/Automobile.csv (baked into the image)
```

## Project structure

```
.
├── server/car_dealer_server.py   # MCP server: the 8 tools
├── server/cars_data.py           # data loading and cleaning (used by the server and the EDA)
├── client/demo_client.py         # scripted demo client (Streamable HTTP)
├── tests/test_tools.py           # pytest suite
├── eda/eda.ipynb                 # exploratory data analysis (with outputs)
├── data/Automobile.csv           # dataset
├── .devcontainer/devcontainer.json
├── Dockerfile                    # python:3.12-slim, non-root user
├── docker-compose.yml            # docker compose up → port 8000
├── requirements.txt              # server deps (pinned)
└── requirements-dev.txt          # + client, tests, EDA
```

## Resources & Links

**Dataset**
- [Automobile dataset on Kaggle](https://www.kaggle.com/datasets/tawfikelmetwally/automobile-dataset): the source of `data/Automobile.csv`

**Model Context Protocol**
- [modelcontextprotocol.io](https://modelcontextprotocol.io/): what MCP is, with guides for building servers and clients
- [MCP specification](https://modelcontextprotocol.io/specification/latest): the protocol itself (JSON-RPC, tools, transports)
- [MCP Python SDK docs](https://py.sdk.modelcontextprotocol.io/) and [repository](https://github.com/modelcontextprotocol/python-sdk): the SDK this server is built on (`mcp` on [PyPI](https://pypi.org/project/mcp/))

**Clients and tooling**
- [Claude Code: connect to MCP servers](https://code.claude.com/docs/en/mcp): `claude mcp add`, scopes and `/mcp`
- [Docker Compose docs](https://docs.docker.com/compose/)
- [Development Containers specification](https://containers.dev/) and [VS Code: Developing inside a Container](https://code.visualstudio.com/docs/devcontainers/containers)
