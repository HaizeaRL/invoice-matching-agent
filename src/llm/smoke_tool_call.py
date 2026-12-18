import logging

import ollama
from config import paths, setup_logging, load_config
from llm.model_setup import ensure_model

def find_subsidiary(nif=None, name=None):
    return [{"subsidiary_id": 1, "name": "Demo S.L.", "nif": "B12345678"}]

tools = [
    {
        "type": "function",
        "function": {
            "name": "find_subsidiary",
            "description": "Finds subsidiary information in the database using its NIF or name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "nif": {
                        "type": "string",
                        "description": "The subsidiary's NIF (Tax Identification Number)."
                    },
                    "name": {
                        "type": "string",
                        "description": "The subsidiary's name."
                    }
                },
                "required": [],
                "additionalProperties": False
            }
        }
    }
]


logger = logging.getLogger(__name__)

if __name__ == "__main__":
    setup_logging(paths["project_path"])
    y = load_config(paths["config_path"])
    agent_cfg = y["agent"]

    try:
        ensure_model(agent_cfg)

        client = ollama.Client(host=agent_cfg["base_url"])

        messages = []
        response = client.chat(
            model=agent_cfg["model"],
            messages = [{"role": "user", "content": "Which subsidiary has NIF B12345678?"}],
            tools=tools,
            think=agent_cfg["think"],
        )


        messages.append(response.message)
        logger.info("Raw tool_calls: %s", response.message.tool_calls)
        if response.message.tool_calls:
            # only recommended for models which only return a single tool call
            call = response.message.tool_calls[0]
            result = find_subsidiary(**call.function.arguments)
            # add the tool result to the messages
            messages.append({"role": "tool", "tool_name": call.function.name, "content": str(result)})

            final_response = client.chat( model=agent_cfg["model"],
                    messages=messages,
                    tools=tools,
                    think=agent_cfg["think"],
                )
            logger.info(final_response.message.content)



        logger.info("Think value: %s", response.message.thinking)
        logger.info("Response: %s", response.message.content)
        logger.info(
            "Timing (s): total=%.2f load=%.2f prompt_eval=%.2f generation=%.2f",
            response.total_duration / 1e9,
            response.load_duration / 1e9,
            response.prompt_eval_duration / 1e9,
            response.eval_duration / 1e9,
        )
        logger.info(
            "Tokens: prompt=%d generated=%d tokens/s=%.2f",
            response.prompt_eval_count,
            response.eval_count,
            response.eval_count / (response.eval_duration / 1e9),
        )

    except ollama.ResponseError:
        logger.exception("Ollama API error")
    except ConnectionError:
        logger.exception("Ollama not reachable")
    except RuntimeError:
        logger.exception("Model check failed")