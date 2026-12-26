import os
from loguru import logger

_model = None
_EMBEDDING_DIM = 768

_MODELSCOPE_MODEL_ID = "zjwan461/shibing624_text2vec-base-chinese"
_HF_MODEL_ID = "shibing624/text2vec-base-chinese"


def _find_local_snapshot(hf_cache_dir: str, model_id: str) -> str | None:
    model_dir_name = f"models--{model_id.replace('/', '--')}"
    snapshots_dir = os.path.join(hf_cache_dir, model_dir_name, "snapshots")
    if not os.path.isdir(snapshots_dir):
        return None
    commits = sorted(os.listdir(snapshots_dir))
    if not commits:
        return None
    latest = os.path.join(snapshots_dir, commits[-1])
    if os.path.isfile(os.path.join(latest, "config.json")):
        return latest
    return None


def _resolve_model_path() -> str:
    hf_cache = os.path.expanduser("~/.cache/huggingface/hub")
    local_snapshot = _find_local_snapshot(hf_cache, _HF_MODEL_ID)
    if local_snapshot:
        logger.info(f"Using local cached model snapshot: {local_snapshot}")
        return local_snapshot

    ms_cache = os.path.expanduser("~/.cache/modelscope/hub")
    ms_local = os.path.join(ms_cache, _MODELSCOPE_MODEL_ID)
    if os.path.isdir(ms_local) and os.path.isfile(os.path.join(ms_local, "config.json")):
        logger.info(f"Using ModelScope cached model: {ms_local}")
        return ms_local

    try:
        from modelscope import snapshot_download
        logger.info(f"Downloading model from ModelScope: {_MODELSCOPE_MODEL_ID}")
        local_dir = snapshot_download(_MODELSCOPE_MODEL_ID, cache_dir=ms_cache)
        logger.info(f"ModelScope model downloaded to: {local_dir}")
        return local_dir
    except ImportError:
        logger.warning("modelscope not installed, falling back to HuggingFace")
    except Exception as e:
        logger.warning(f"ModelScope download failed: {e}, falling back to HuggingFace")

    logger.info(f"Falling back to HuggingFace: {_HF_MODEL_ID}")
    return _HF_MODEL_ID


def get_embedding_model():
    global _model
    if _model is None:
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        from text2vec import SentenceModel
        model_path = _resolve_model_path()
        _model = SentenceModel(model_path)
        logger.info(f"text2vec model loaded from: {model_path}")
    return _model


def get_embeddings(text: str) -> list[float]:
    model = get_embedding_model()
    vec = model.encode(text)
    return vec.tolist()


def get_embeddings_batch(texts: list[str]) -> list[list[float]]:
    model = get_embedding_model()
    vecs = model.encode(texts)
    return [v.tolist() for v in vecs]


def get_embedding_dim() -> int:
    # 动态测量实际向量维度，首次调用时计算并缓存；模型未加载时回退到 768
    global _EMBEDDING_DIM
    if _EMBEDDING_DIM is None:
        if _model is not None:
            try:
                _EMBEDDING_DIM = len(_model.encode("dimension probe").tolist())
            except Exception as e:
                logger.warning(f"Failed to measure embedding dimension, fallback to 768: {e}")
                _EMBEDDING_DIM = 768
        else:
            return 768
    return _EMBEDDING_DIM
