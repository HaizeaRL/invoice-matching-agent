import sqlite3
import logging
import ollama
import inspect
import json
import shutil
import time
from datetime import datetime
from db.init_db import connect_to_database
from config import paths, setup_logging, load_config
from samples_generator import get_dataset_name, build_dataset_paths
from llm.model_setup import ensure_model
from agent.tools import tools, TOOL_FUNCTIONS

logger = logging.getLogger(__name__)


def get_invoice_data(conn, invoice_id, data_path):

    cursor = conn.cursor()
    cursor.execute("""
        SELECT file_path
        FROM invoice
        WHERE id = ?
    """, (invoice_id,))

    row = cursor.fetchone()
    if row is None:
        raise ValueError(f"No invoice found with id: {invoice_id}")

    return (data_path / row[0]).read_text(encoding="utf-8")


def execute_tool(conn, invoice_id, name, arguments):

    # check tool name
    if name not in TOOL_FUNCTIONS:
        return {"error": f"Unknown tool '{name}'. Valid tools: {list(TOOL_FUNCTIONS)}"}

    # fix, fixed args before correct arguments check
    fixed = {"conn": conn}
    if name == "register_decision":
        fixed["invoice_id"] = invoice_id

    # check correct arguments
    func = TOOL_FUNCTIONS[name]
    try:
        inspect.signature(func).bind(**fixed, **arguments)
    except TypeError as e:
        return {"error": f"Invalid arguments for {name}: {e}"}

    return func(**fixed, **arguments)


def write_trace(trace_path, record):
    with open(trace_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


SYSTEM_PROMPT = """You match supplier invoices to purchase orders.

Find the purchase order that matches the invoice sent by the user.
Use the tools to look up the data. Never invent data.

An invoice matches a purchase order when:
- the provider is the same (ISSUER in the invoice)
- the subsidiary is the same (BILL TO in the invoice)
- every invoice line is in the order, with the same product and quantity

The invoice may not include the order reference, the SKU or the full
subsidiary data. Missing data is not a reason for no_match: search with
the data you have.

If one order matches, register "matched". If no order matches after
searching, register "no_match".

Always finish by calling register_decision. Never finish with a text answer."""


def run_agent(client, agent_cfg, conn, invoice_id, invoice_txt, trace_path):

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": invoice_txt},
    ]

    for turn in range(1, agent_cfg["max_turns"] + 1):

        start = time.perf_counter()
        response = client.chat(
            model=agent_cfg["model"],
            messages=messages,
            tools=tools,
            think=agent_cfg["think"],
            options=agent_cfg["options"],
        )
        latency = time.perf_counter() - start
        messages.append(response.message)

        # trace: one line per model call
        write_trace(trace_path, {
            "event": "llm",
            "invoice_id": invoice_id,
            "turn": turn,
            "latency_s": round(latency, 2),
            "tokens_in": response.prompt_eval_count,
            "tokens_out": response.eval_count,
            "content": response.message.content,
        })

        # no tool requested: remind the model and try again
        if not response.message.tool_calls:
            print(f"[{turn}] no tool call")
            messages.append({"role": "user", "content": "No decision registered yet. Call a tool or register_decision."})
            continue

        # run every requested tool and send the result back
        for call in response.message.tool_calls:
            name = call.function.name
            arguments = call.function.arguments
            result = execute_tool(conn, invoice_id, name, arguments)
            print(f"[{turn}] {name}({arguments}) -> {result}")

            # trace: one line per tool
            write_trace(trace_path, {
                "event": "tool",
                "invoice_id": invoice_id,
                "turn": turn,
                "tool": name,
                "arguments": arguments,
                "result": result,
            })

            messages.append({"role": "tool", "tool_name": name, "content": json.dumps(result, ensure_ascii=False)})

            # decision saved: the invoice is finished
            if name == "register_decision" and result.get("success"):
                return "decision", turn

    return "max_turns", agent_cfg["max_turns"]

def invoice_list(conn, limit):

    cursor = conn.cursor()
    cursor.execute("SELECT id FROM invoice ORDER BY id LIMIT ?", (limit,))

    rows = cursor.fetchall()

    return [row[0] for row in rows]



if __name__ == "__main__":

    setup_logging(paths["project_path"])
    y = load_config(paths["config_path"])
    agent_cfg = y["agent"]

    # dataset paths (database and invoices from the same dataset)
    dataset_paths = build_dataset_paths(paths, get_dataset_name(y))

    # one trace file per run
    log_path = paths["project_path"] / "logs"
    log_path.mkdir(exist_ok=True)
    trace_path = log_path / f"trace_{datetime.now():%Y%m%d_%H%M%S}.jsonl"

    conn = None
    try:

        # ensure model
        ensure_model(agent_cfg)    

        # trace: run configuration
        write_trace(trace_path, {
            "event": "run",
            "dataset": get_dataset_name(y),
            "agent_cfg": agent_cfg,
            "system_prompt": SYSTEM_PROMPT,
        })

        # work on a clean copy: the seed database is never modified
        run_db_path = dataset_paths["data_path"] / "run.db"
        shutil.copy(dataset_paths["database_path"], run_db_path)
        conn = connect_to_database(run_db_path)

        # ensure ollama client
        client = ollama.Client(host=agent_cfg["base_url"])

        # obtain invoice list    
        invoices = invoice_list(conn, 3)
        for invoice_id in invoices:

            # select invoice
            invoice_txt = get_invoice_data(conn, invoice_id, dataset_paths["data_path"])

            # run agent
           
            reason, turns = run_agent(client, agent_cfg, conn, invoice_id, invoice_txt, trace_path)
            print("end:", invoice_id, reason, "turns:", turns)

            # trace: one last line per invoice
            write_trace(trace_path, {"event": "end", "invoice_id": invoice_id, "reason": reason, "turns": turns})

    except ollama.ResponseError:
        logger.exception("Ollama API error")
    except ConnectionError:
        logger.exception("Ollama not reachable")
    except sqlite3.Error:
        logger.exception("Database error.")
        raise
    finally:
        if conn is not None:
            conn.close()