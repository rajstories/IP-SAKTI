"""Local checkpoint adapters. Retrieval and reranking run in separate CLI processes."""

import importlib.metadata
import json
import os
import re
import tempfile
from pathlib import Path

import numpy as np
import torch

from research.engine import digest, rank
from .ingest import sha256

MODELS = json.loads(Path(__file__).with_name("models.json").read_text())
QUERY_INSTRUCTION = "Retrieve regulatory passages that answer the question, preserving exact identifiers and applicability conditions."
GEMMA_QUERY = "task: search result | query: "
GEMMA_DOC = "title: none | text: "
RERANK_PREFIX = ('<|im_start|>system\nJudge whether the Document meets the requirements based on the Query '
                 'and the Instruct provided. Note that the answer can only be "yes" or "no".'
                 '<|im_end|>\n<|im_start|>user\n')
RERANK_SUFFIX = "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"


class CheckpointUnavailable(RuntimeError):
    pass


def package_version(name):
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def checkpoint(key, hub):
    from huggingface_hub import snapshot_download

    spec = dict(MODELS[key])
    revision = os.getenv(f"IP_SAKTI_{key.upper()}_REVISION", spec["revision"])
    if not revision or not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise CheckpointUnavailable(f"{key}: set IP_SAKTI_{key.upper()}_REVISION to a verified 40-character commit")
    try:
        path = Path(snapshot_download(spec["id"], revision=revision, cache_dir=hub, local_files_only=True))
    except Exception as exc:
        raise CheckpointUnavailable(f"{spec['id']}@{revision} absent from local cache {hub}") from exc
    weights = list(path.glob("*.safetensors"))
    if key == "bge":
        weights.extend(path.glob("pytorch_model.bin"))
        weights.extend(path.glob("sparse_linear.pt"))
    if not (path / "config.json").is_file() or not weights:
        raise CheckpointUnavailable(f"No complete local configuration/weights for {spec['id']}@{revision}")
    for index in path.glob("*.safetensors.index.json"):
        shards = set(json.loads(index.read_text())["weight_map"].values())
        if not all((path / shard).is_file() for shard in shards):
            raise CheckpointUnavailable(f"Missing weight shard(s) for {spec['id']}@{revision}")
    if key == "bge" and (not (path / "sparse_linear.pt").is_file()
                         or not (path / "colbert_linear.pt").is_file()
                         or not any(weight.name != "sparse_linear.pt" for weight in weights)):
        raise CheckpointUnavailable(f"BGE-M3 encoder or head weights missing at {path}")
    resolved = {**spec, "revision": revision}
    if key == "qwen35":
        from hashlib import file_digest
        hashes = {}
        for weight in sorted(weights):
            with weight.open("rb") as stream:
                hashes[weight.name] = file_digest(stream, "sha256").hexdigest()
        if revision == spec["revision"] and hashes != spec["weight_sha256"]:
            raise CheckpointUnavailable(f"Qwen3.5 weights do not match the pinned publisher digest at {path}")
        resolved["weight_sha256"] = hashes
    return path, resolved


def normalize(matrix, dimension):
    matrix = np.asarray(matrix, dtype=np.float32)
    if matrix.ndim != 2 or matrix.shape[1] != dimension or not np.isfinite(matrix).all():
        raise ValueError(f"Expected finite embedding vectors of dimension {dimension}, got {matrix.shape}")
    norm = np.linalg.norm(matrix, axis=1, keepdims=True)
    if (norm == 0).any() or not np.isfinite(norm).all():
        raise ValueError("Invalid embedding norm")
    return matrix / norm


def batches(values, size):
    for start in range(0, len(values), size):
        yield values[start:start + size]


class NeuralEncoder:
    def __init__(self, key, hub, *, device="cpu", batch_size=4, max_tokens=512, vision=False):
        from transformers import AutoConfig, AutoModel, AutoProcessor, AutoTokenizer

        path, self.spec = checkpoint(key, hub)
        self.key, self.device, self.batch, self.max_tokens = key, device, batch_size, max_tokens
        self.vision = vision
        self.meta = {"model": self.spec, "device": device, "dtype": "float32", "batch": batch_size,
                     "max_tokens": max_tokens, "vision": vision, "preprocessing": 1,
                     "transformers": package_version("transformers"), "torch": torch.__version__,
                     "flag_embedding": package_version("FlagEmbedding"), "query_instruction": QUERY_INSTRUCTION,
                     "gemma_query_prefix": GEMMA_QUERY, "gemma_doc_prefix": GEMMA_DOC}
        if key == "bge":
            from FlagEmbedding import BGEM3FlagModel
            self.model = BGEM3FlagModel(str(path), use_fp16=False, devices=[device])
            return
        if key == "gemma":
            config = AutoConfig.from_pretrained(path, local_files_only=True)
            config.audio_config = None
            if not vision:
                config.vision_config = None
            self.model = AutoModel.from_pretrained(path, config=config, local_files_only=True,
                                                   use_safetensors=True, torch_dtype=torch.float32)
            self.processor = AutoProcessor.from_pretrained(path, local_files_only=True) if vision else None
        else:
            self.model = AutoModel.from_pretrained(path, local_files_only=True, use_safetensors=True,
                                                   torch_dtype=torch.float32)
        self.model.to(device).eval()
        self.tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
        if key == "qwen":
            self.tokenizer.padding_side = "left"

    def encode(self, values, *, role, sparse=False):
        if not values:
            raise ValueError("No model inputs")
        if self.key == "bge":
            output = self.model.encode(values, batch_size=self.batch, max_length=self.max_tokens,
                                       return_dense=not sparse, return_sparse=sparse, return_colbert_vecs=False)
            if sparse:
                rows = [{str(k): float(v) for k, v in row.items()} for row in output["lexical_weights"]]
                if len(rows) != len(values) or any(not np.isfinite(list(row.values())).all() for row in rows):
                    raise ValueError("Invalid BGE sparse output")
                return rows
            return normalize(output["dense_vecs"], self.spec["dimension"])
        arrays = []
        for batch in batches(values, self.batch):
            if role == "image":
                if not self.vision:
                    raise ValueError("Image encoding requires the vision tower")
                messages = [[{"role": "user", "content": [{"type": "image", "url": value}]}] for value in batch]
                encoded = self.processor.apply_chat_template(messages, tokenize=True, return_dict=True,
                                                              return_tensors="pt", padding=True)
            else:
                if self.key == "gemma":
                    prefix = GEMMA_QUERY if role == "query" else GEMMA_DOC
                else:
                    prefix = f"Instruct: {QUERY_INSTRUCTION}\nQuery: " if role == "query" else ""
                encoded = self.tokenizer([prefix + value for value in batch], padding=True, truncation=True,
                                         max_length=self.max_tokens, return_tensors="pt")
            inputs = encoded.to(self.device)
            with torch.inference_mode():
                hidden = self.model(**inputs).last_hidden_state
                if self.key == "qwen":
                    pooled = hidden[:, -1]
                else:
                    mask = inputs["attention_mask"].unsqueeze(-1)
                    pooled = (hidden * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1)
            arrays.append(pooled.float().cpu().numpy())
        return normalize(np.concatenate(arrays), self.spec["dimension"])


def cached_index(encoder, contents, provenance, directory, *, role="document", sparse=False):
    entries = [{"sha256": sha256(value.encode()), "provenance": source}
               for value, source in zip(contents, provenance, strict=True)]
    if role == "image":
        for entry, value in zip(entries, contents, strict=True):
            entry["sha256"] = sha256(Path(value).read_bytes())
    key = digest({"entries": entries, "model": encoder.meta, "role": role, "sparse": sparse})
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (key + (".json" if sparse else ".npy"))
    if path.is_file():
        if sparse:
            rows = json.loads(path.read_text())
            if len(rows) != len(contents) or any(not np.isfinite(list(row.values())).all() for row in rows):
                raise ValueError("Invalid sparse cache")
        else:
            rows = normalize(np.load(path, allow_pickle=False), encoder.spec["dimension"])
            if len(rows) != len(contents):
                raise ValueError("Dense cache row count mismatch")
        return rows, path, True
    values = encoder.encode(contents, role=role, sparse=sparse)
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            if sparse:
                stream.write(json.dumps(values, allow_nan=False).encode())
            else:
                np.save(stream, values, allow_pickle=False)
            stream.flush()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
    return values, path, False


def score_index(index, query, *, sparse=False):
    if sparse:
        vector = query[0]
        return np.asarray([sum(weight * row.get(token, 0.0) for token, weight in vector.items()) for row in index])
    return index @ query[0]


def rrf(*orders, constant=60):
    scores = {}
    for order in orders:
        for position, identifier in enumerate(dict.fromkeys(order), 1):
            scores[identifier] = scores.get(identifier, 0.0) + 1 / (constant + position)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


class QwenReranker:
    def __init__(self, hub, device="cpu", batch_size=2, max_tokens=512):
        from transformers import AutoModelForCausalLM, AutoTokenizer

        path, self.spec = checkpoint("reranker", hub)
        self.tokenizer = AutoTokenizer.from_pretrained(path, padding_side="left", local_files_only=True)
        self.model = AutoModelForCausalLM.from_pretrained(path, local_files_only=True, use_safetensors=True,
                                                          torch_dtype=torch.float32).to(device).eval()
        self.device, self.batch, self.max_tokens = device, batch_size, max_tokens
        self.prefix = self.tokenizer.encode(RERANK_PREFIX, add_special_tokens=False)
        self.suffix = self.tokenizer.encode(RERANK_SUFFIX, add_special_tokens=False)
        self.labels = [self.tokenizer.encode(word, add_special_tokens=False) for word in ("no", "yes")]
        if any(len(label) != 1 for label in self.labels):
            raise ValueError("Reranker labels must be single model tokens")
        self.labels = [label[0] for label in self.labels]

    def rerank(self, question, candidates):
        pairs = [f"<Instruct>: {QUERY_INSTRUCTION}\n<Query>: {question}\n<Document>: {hit['text']}"
                 for hit in candidates]
        output = []
        for batch in batches(pairs, self.batch):
            body = self.tokenizer(batch, add_special_tokens=False, truncation=True,
                                  max_length=self.max_tokens - len(self.prefix) - len(self.suffix))["input_ids"]
            inputs = self.tokenizer.pad({"input_ids": [self.prefix + ids + self.suffix for ids in body]},
                                        padding=True, return_tensors="pt").to(self.device)
            with torch.inference_mode():
                logits = self.model(**inputs, use_cache=False, logits_to_keep=1).logits[:, -1, self.labels].float()
                output.extend(logits.softmax(dim=-1)[:, 1].cpu().tolist())
        if not np.isfinite(output).all():
            raise ValueError("Non-finite reranker score")
        return [{**candidates[i], "candidate_score": candidates[i]["score"], "score": output[i]}
                for i in rank(np.asarray(output))]
