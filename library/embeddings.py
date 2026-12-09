from functools import lru_cache

import numpy as np
import onnxruntime as ort
from django.conf import settings
from tokenizers import Tokenizer

MAX_TOKENS = 512
APOSTROPHE_VARIANTS = "‘’ʻʼʽ´\x60"
APOSTROPHES = str.maketrans(dict.fromkeys(APOSTROPHE_VARIANTS, "'"))


class Encoder:
    def __init__(self, model_dir, threads):
        ort.disable_telemetry_events()
        self.tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
        self.pad_id = self.tokenizer.token_to_id("<pad>")
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(model_dir / "model_quantized.onnx"),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )
        self.input_names = [model_input.name for model_input in self.session.get_inputs()]

    def offsets(self, text):
        return self.tokenizer.encode(text.translate(APOSTROPHES), add_special_tokens=False).offsets

    def encode(self, texts, *, kind):
        batch = self.tokenizer.encode_batch(
            [f"{kind}: {text.translate(APOSTROPHES)}" for text in texts]
        )
        token_ids = [item.ids[: MAX_TOKENS - 1] + item.ids[-1:] for item in batch]
        shape = (len(token_ids), max(map(len, token_ids)))
        ids = np.full(shape, self.pad_id, dtype=np.int64)
        mask = np.zeros(shape, dtype=np.int64)
        for row, tokens in enumerate(token_ids):
            ids[row, : len(tokens)] = tokens
            mask[row, : len(tokens)] = 1

        inputs = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
        (hidden_states,) = self.session.run(
            ["last_hidden_state"], {name: inputs[name] for name in self.input_names}
        )
        pooled = (hidden_states * mask[..., None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
        norms = np.linalg.norm(pooled, axis=1, keepdims=True)
        return (pooled / norms).astype(np.float32).tolist()


@lru_cache(maxsize=1)
def get_encoder():
    return Encoder(settings.EMBEDDING_MODEL_DIR, settings.EMBEDDING_THREADS)
