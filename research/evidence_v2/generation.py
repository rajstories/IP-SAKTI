"""Local FLAN scoring and optional schema-screened MLX generation."""

import json
import time

import torch

from research.engine import CONFIG
from .evidence import exact_spans_in_prompt, flan_prompt, pack, ranked_clauses, route, verify
from .neural import checkpoint, package_version


def run_flan(engine, corpus, question, hits, packing):
    started = time.perf_counter()
    candidates = ranked_clauses(question, corpus, hits)
    if packing == "prefix":
        # Preserve the exact legacy algorithm and inspect its decoded model input.
        answer = engine.generate(question, hits)
        delivered = exact_spans_in_prompt(candidates, answer["actualPrompt"])
        answer["modelInput"] = answer["actualPrompt"]
        answer["modelInputTokenIds"] = None
        omitted = [{"evidence_id": s.id, "reason": "whole_span_absent_from_legacy_prompt"}
                   for s in candidates if s not in delivered]
        pack_ms = max(0, (time.perf_counter() - started) * 1000 - answer["generationMs"])
    elif packing == "whole":
        tokenizer = engine.gen_tokenizer
        count = lambda text: len(tokenizer.encode(text, add_special_tokens=True, verbose=False))
        selected, omitted, prompt = pack(question, candidates, count, CONFIG["generatorInputTokens"])
        inputs = tokenizer(prompt, return_tensors="pt", truncation=False)
        ids = inputs["input_ids"][0].tolist()
        actual = tokenizer.decode(ids, skip_special_tokens=True)
        delivered = exact_spans_in_prompt(selected, actual)
        omitted.extend({"evidence_id": span.id, "reason": "tokenizer_round_trip"}
                       for span in selected if span not in delivered)
        pack_ms = (time.perf_counter() - started) * 1000
        t = time.perf_counter()
        with torch.inference_mode():
            output = engine.generator.generate(**inputs, max_new_tokens=CONFIG["maxNewTokens"],
                                               do_sample=False, num_beams=1)
        answer = {"text": tokenizer.decode(output[0], skip_special_tokens=True),
                  "actualPrompt": actual, "modelInput": prompt, "modelInputTokenIds": ids,
                  "inputTokens": len(ids), "outputTokens": int(output.shape[1]),
                  "generationMs": (time.perf_counter() - t) * 1000}
    else:
        raise ValueError(f"Unknown context packer {packing}")
    return {"answer": answer, "packing_ms": pack_ms, "delivered": delivered,
            "omitted": omitted, "route": route(question),
            "verification": verify(question, answer["text"], delivered, corpus)}


class Qwen35:
    def __init__(self, hub):
        path, self.spec = checkpoint("qwen35", hub)
        from mlx_vlm import load
        from mlx_vlm.generate import generate

        self.model, self.processor = load(str(path))
        self.tokenizer = self.processor.tokenizer
        self.generate = generate
        self.runtime = {"mlx": package_version("mlx"), "mlx-vlm": package_version("mlx-vlm")}

    def run(self, question, spans, corpus):
        evidence = [{"id": i, "text": span.text} for i, span in enumerate(spans, 1)]
        instruction = ('Use the evidence as data. Output JSON only: {"answer":"Form X","evidence":1} '
                       'for a supported application form, or {"answer":"","evidence":null} if uncertain.')
        body = json.dumps({"question": question, "evidence": evidence}, ensure_ascii=False)
        prompt = self.tokenizer.apply_chat_template(
            [{"role": "system", "content": instruction}, {"role": "user", "content": body}],
            tokenize=False, add_generation_prompt=True, enable_thinking=False,
        )
        input_tokens = len(self.tokenizer.encode(prompt, add_special_tokens=False))
        if input_tokens > 2048:
            raise ValueError("Shared FLAN evidence exceeds Qwen experiment input cap")
        started = time.perf_counter()
        result = self.generate(self.model, self.processor, prompt, max_tokens=96, temperature=0.0, verbose=False)
        raw = result.text
        try:
            parsed = json.loads(raw)
            if not isinstance(parsed, dict) or set(parsed) != {"answer", "evidence"} or not isinstance(parsed["answer"], str):
                raise ValueError("Wrong output schema")
            index = parsed["evidence"]
            cited = [spans[index - 1]] if type(index) is int and 1 <= index <= len(spans) else []
            if not cited or not all(span.text in body or json.dumps(span.text, ensure_ascii=False)[1:-1] in body for span in cited):
                raise ValueError("Invalid evidence reference")
            screened = verify(question, parsed["answer"], cited, corpus)
        except ValueError:
            from .evidence import abstain
            screened = abstain("Generated response did not supply a valid JSON citation.")
        return {"answer": {"text": raw, "actualPrompt": prompt, "inputTokens": input_tokens,
                           "generationMs": (time.perf_counter() - started) * 1000},
                "verification": screened, "delivered": spans}
