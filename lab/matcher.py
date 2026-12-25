"""Match reviewed problem descriptions against a fixed OCR method inventory."""
import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parents[1]
METHODS = json.loads((ROOT / "data/methods.json").read_text())
MODEL = "all-MiniLM-L6-v2 INT8 / 1110a243"
MODEL_DIR = ROOT / ".runtime/downloads"


class Matcher:
    def __init__(self):
        config = ort.SessionOptions()
        config.intra_op_num_threads = 1
        config.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(MODEL_DIR / "model.onnx"), sess_options=config, providers=["CPUExecutionProvider"]
        )
        self.tokenizer = Tokenizer.from_file(str(MODEL_DIR / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding()
        self.method_vectors = self.encode([method["capability"] for method in METHODS])

    def encode(self, texts):
        batch = self.tokenizer.encode_batch(texts)
        inputs = {
            "input_ids": np.array([token.ids for token in batch], dtype=np.int64),
            "attention_mask": np.array([token.attention_mask for token in batch], dtype=np.int64),
            "token_type_ids": np.array([token.type_ids for token in batch], dtype=np.int64),
        }
        accepted = {item.name for item in self.session.get_inputs()}
        hidden = self.session.run(
            None, {name: matrix for name, matrix in inputs.items() if name in accepted}
        )[0]
        mask = inputs["attention_mask"][:, :, None]
        pooled = (hidden * mask).sum(axis=1) / mask.sum(axis=1)
        return pooled / np.linalg.norm(pooled, axis=1, keepdims=True)

    def rank(self, texts):
        matches = []
        for row in self.encode(texts) @ self.method_vectors.T:
            order = sorted(range(len(METHODS)), key=lambda idx: (-row[idx], METHODS[idx]["id"]))
            matches.append([
                {"method": METHODS[idx]["id"], "score": round(float(row[idx]), 6)}
                for idx in order
            ])
        return matches
