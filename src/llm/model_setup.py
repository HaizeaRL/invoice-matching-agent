import logging
import ollama

# load logger
logger = logging.getLogger(__name__)


def get_local_models(client):
    # name -> digest of the models already in Ollama
    return {m.model: m.digest for m in client.list().models}


def pull_model(client, model):
    # stream=True returns a generator: the download only advances while we iterate
    last_logged = {}
    for progress in client.pull(model, stream=True):
        if progress.total and progress.completed:
            pct = int(progress.completed * 100 / progress.total)
            step = pct // 10 * 10
            # log each layer every 10 %, not every event
            if last_logged.get(progress.digest) != step:
                last_logged[progress.digest] = step
                logger.info("Pulling %s: %s %d%%", model, progress.status, step)
        elif progress.status:
            logger.info("Pulling %s: %s", model, progress.status)


def ensure_model(cfg):  # cfg = agent block of the YAML

    model = cfg["model"]              # "qwen3.5:4b"
    expected = cfg["model_digest"]    # "d8b0f5e9760c"
    base_url = cfg["base_url"]

    # 1. Is Ollama reachable? (no retries)
    client = ollama.Client(host=base_url)
    try:
        local_models = get_local_models(client)
    except ConnectionError:
        logger.error("Ollama not reachable at %s. Install it and start it", base_url)
        raise

    # 2. Is the model downloaded? If not, pull it
    if model not in local_models:
        logger.info("Model %s not found locally, pulling (~3.3 GB)", model)
        try:
            pull_model(client, model)
        except (ollama.ResponseError, ConnectionError):
            logger.exception("Pull failed for %s", model)
            raise
        local_models = get_local_models(client)

    # 3. Is it the expected model? (always checked, also when already present)
    digest = local_models[model]
    if not digest.startswith(expected):
        logger.error("Digest mismatch for %s: expected %s, got %s", model, expected, digest)
        raise RuntimeError(f"Digest mismatch for {model}: expected {expected}, got {digest}")

    # 4. All good: return what will be used (for the results header)
    logger.info("LLM ready: model=%s digest=%s base_url=%s", model, digest[:12], base_url)
    return {"model": model, "digest": digest, "base_url": base_url}