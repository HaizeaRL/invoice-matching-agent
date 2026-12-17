import ollama
import yaml
from config import paths, setup_logging, load_config
from llm.model_setup import ensure_model

if __name__ == "__main__":
    setup_logging(paths["project_path"])
    y = load_config(paths["config_path"])
    info = ensure_model(y["agent"])
    print(info)

    '''# Load YAML configuration
    try:
        with open(
            paths["project_path"] / "config.yaml",
            encoding="utf-8"
        ) as stream:
            y = yaml.safe_load(stream)

    except yaml.YAMLError as exc:
        print(f"Error loading YAML: {exc}")
        raise

    # Ollama client
    try:
        client = ollama.Client(
            host=y["agent"]["base_url"]
        )

        response = client.chat(
            model=y["agent"]["model"],
            messages=[
                {
                    "role": "user",
                    "content": "What is the difference between a list and a tuple in Python? answer very briefly"
                }
            ],
            think=y["agent"]["think"]
        )

        print(f"Think value: {response.message.thinking}")
        print(f"Response: {response["message"]["content"]}")
        print(f"Total time: {response['total_duration'] / 1e9:.2f} s")
        print(f"Load time: {response['load_duration'] / 1e9:.2f} s")
        print(f"Prompt eval time: {response['prompt_eval_duration'] / 1e9:.2f} s")
        print(f"Generation time: {response['eval_duration'] / 1e9:.2f} s")

        print(f"Prompt tokens: {response['prompt_eval_count']}")
        print(f"Generated tokens: {response['eval_count']}")

        tokens_per_second = (
            response['eval_count'] / (response['eval_duration'] / 1e9)
        )

        print(f"Tokens/s: {tokens_per_second:.2f}")

    except ollama.ResponseError as exc:
        print(f"Ollama API error: {exc}")

    except (ConnectionError, OSError) as exc:
        print(f"Connection error: {exc}")'''