"""Configuration partagée du VLM, lue une fois au démarrage du processus."""
import os


VLM_MODEL = os.getenv("VLM_MODEL", "qwen3-vl:2b-instruct").strip() or "qwen3-vl:2b-instruct"
_is_moondream = VLM_MODEL.lower().startswith("moondream")
_model_name, _, _model_tag = VLM_MODEL.lower().partition(":")
_is_qwen3_vl_instruct = _model_name == "qwen3-vl" and "instruct" in _model_tag
_temperature = os.getenv("VLM_TEMPERATURE", "0" if _is_moondream or _is_qwen3_vl_instruct else "")
_default_num_predict = "150" if _is_moondream else "384" if _is_qwen3_vl_instruct else ""
_num_predict = os.getenv("VLM_NUM_PREDICT", _default_num_predict)
VLM_TEMPERATURE = float(_temperature) if _temperature else None
VLM_NUM_PREDICT = int(_num_predict) if _num_predict else None
_num_ctx = os.getenv("VLM_NUM_CTX", "4096" if _is_qwen3_vl_instruct else "")
_num_gpu = os.getenv("VLM_NUM_GPU", "0" if _is_qwen3_vl_instruct else "")
VLM_NUM_CTX = int(_num_ctx) if _num_ctx else None
VLM_NUM_GPU = int(_num_gpu) if _num_gpu else None
VLM_TIMEOUT = float(os.getenv("VLM_TIMEOUT", "300"))
VLM_IMAGE_MAX_SIDE = int(os.getenv("VLM_IMAGE_MAX_SIDE", "1280"))
VLM_KEEP_ALIVE = os.getenv("VLM_KEEP_ALIVE", "0")


def generation_options():
    """Retourne des options Ollama surchargeables pour les autres modèles."""
    return {
        key: value
        for key, value in (
            ("temperature", VLM_TEMPERATURE),
            ("num_predict", VLM_NUM_PREDICT),
            ("num_ctx", VLM_NUM_CTX),
            ("num_gpu", VLM_NUM_GPU),
        )
        if value is not None
    }
