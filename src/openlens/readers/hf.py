"""Hugging Face OCR / vision-language models as readers and witnesses."""

from __future__ import annotations

import re
from typing import Dict, List, Optional

from ..text import tokenize_output
from ..types import Page, Word
from .base import Reader

#: Short names for well-tested OCR models on the Hugging Face Hub.
#:
#: ``runner`` picks how the model is driven:
#:
#: * ``"generate"`` (default): ``AutoProcessor`` + ``AutoModelForImageTextToText``. Chat models
#:   get the prompt through their chat template; models without one (GOT-OCR2) get the image
#:   alone and build their own OCR prompt.
#: * ``"infer"``: remote-code models that ship their own ``model.infer(tokenizer, prompt,
#:   image_file, ...)`` (DeepSeek-OCR family). These need ``trust_remote_code`` and CUDA, and
#:   take a model-specific ``prompt``.
PRESETS: Dict[str, Dict] = {
    # small and fast: good default witnesses
    "got-ocr2": {"model": "stepfun-ai/GOT-OCR-2.0-hf"},  # transformers >= 4.49
    "xiaomi-ocr": {"model": "xiaomi-research/Xiaomi-OCR-0"},  # qwen3_5, transformers >= 5.2
    # larger, stronger
    "nanonets-ocr2": {"model": "nanonets/Nanonets-OCR2-3B"},  # qwen2_5_vl
    "chandra-ocr2": {"model": "datalab-to/chandra-ocr-2"},  # qwen3_5, transformers >= 5.2
    "unlimited-ocr": {
        "model": "baidu/Unlimited-OCR",
        "trust_remote_code": True,
        "runner": "infer",
        "prompt": "<image>document parsing.",
        "infer_kwargs": {"no_repeat_ngram_size": 35, "ngram_window": 128},
    },
    "deepseek-ocr2": {
        "model": "deepseek-ai/DeepSeek-OCR-2",
        "trust_remote_code": True,
        "runner": "infer",
        "prompt": "<image>\nFree OCR. ",
    },
}

DEFAULT_PROMPT = (
    "Transcribe every piece of text in this image exactly as written, in natural reading order. "
    "Keep original spelling, typos, punctuation, numbers and capitalization. "
    "Do not correct, translate, summarize or add anything. Output plain text only."
)

#: Model families whose turn ends with ``<|im_end|>`` but whose generation config does not stop there.
_STOP_STRINGS = {"got_ocr2": "<|im_end|>"}

#: Loaded (model, processor) pairs, shared by transcribers of the same model in this process.
_LOADED: Dict[tuple, tuple] = {}

_THINK = re.compile(r"<think>.*?(</think>|$)", re.S)


def resolve(spec: str) -> Dict:
    """Turn a preset name or a model id into loader kwargs."""
    if spec in PRESETS:
        return dict(PRESETS[spec])
    return {"model": spec}


def _pick_device(device: Optional[str]) -> str:
    if device:
        return device
    import torch

    if torch.cuda.is_available():
        return "cuda"
    mps = getattr(torch.backends, "mps", None)
    if mps is not None and mps.is_available():
        return "mps"
    return "cpu"


def _dtype_kwarg() -> str:
    """``dtype`` since transformers 4.56; ``torch_dtype`` before (and deprecated after)."""
    import transformers

    major, minor = (int(x) for x in transformers.__version__.split(".")[:2])
    return "dtype" if (major, minor) >= (4, 56) else "torch_dtype"


def _resolve_dtype(dtype, device: str):
    import torch

    if dtype is None or dtype == "auto":
        # checkpoint dtype (usually bf16) on CUDA; fp16 on Apple MPS, where bf16 runs ~2x slower;
        # fp32 on CPU, where half-precision matmuls are slow
        if device.startswith("mps"):
            return torch.float16
        return torch.float32 if device == "cpu" else "auto"
    if isinstance(dtype, str):
        return getattr(torch, dtype)
    return dtype


class HFTranscriber:
    """Runs a Hugging Face OCR / vision-language model on a page image and returns text.

    Loaded lazily on first use. Any model that loads with ``AutoModelForImageTextToText``
    works: Qwen-VL family (incl. Qwen3.5), GOT-OCR2, SmolVLM, Idefics, PaliGemma, and most OCR
    fine-tunes. Decoding is greedy (deterministic). ``device`` defaults to CUDA, then Apple MPS,
    then CPU.
    """

    def __init__(
        self,
        model: str,
        prompt: Optional[str] = None,
        device: Optional[str] = None,
        max_new_tokens: int = 4096,
        trust_remote_code: Optional[bool] = None,
        dtype: str = "auto",
    ):
        cfg = resolve(model)
        self.model_id = cfg["model"]
        self.trust_remote_code = cfg.get("trust_remote_code", False) if trust_remote_code is None else trust_remote_code
        self.runner = cfg.get("runner", "generate")
        self.infer_kwargs = dict(cfg.get("infer_kwargs", {}))
        self.prompt = prompt if prompt is not None else cfg.get("prompt", DEFAULT_PROMPT)
        self.device = device
        self.max_new_tokens = max_new_tokens
        self.dtype = dtype
        self._model = None
        self._processor = None

    def _load(self):
        if self._model is not None:
            return self._model, self._processor
        try:
            import transformers
        except ImportError as e:  # pragma: no cover
            raise ImportError("Hugging Face models need transformers: pip install 'openlens[hf]'") from e
        device = self.device = _pick_device(self.device)
        key = (self.model_id, self.runner, device, str(self.dtype), self.trust_remote_code)
        if key not in _LOADED:
            common = dict(trust_remote_code=self.trust_remote_code)
            load = {_dtype_kwarg(): _resolve_dtype(self.dtype, device), **common}
            if self.runner == "infer":
                if not device.startswith("cuda"):
                    raise RuntimeError(f"{self.model_id} runs only on CUDA (its remote code calls .cuda())")
                processor = transformers.AutoTokenizer.from_pretrained(self.model_id, **common)
                model = transformers.AutoModel.from_pretrained(self.model_id, use_safetensors=True, **load)
            else:
                processor = transformers.AutoProcessor.from_pretrained(self.model_id, **common)
                model = transformers.AutoModelForImageTextToText.from_pretrained(self.model_id, **load)
            _LOADED[key] = (model.to(device).eval(), processor)
        self._model, self._processor = _LOADED[key]
        return self._model, self._processor

    def _inputs(self, processor, image):
        if getattr(processor, "chat_template", None):
            messages = [
                {
                    "role": "user",
                    "content": [{"type": "image", "image": image}, {"type": "text", "text": self.prompt}],
                }
            ]
            return processor.apply_chat_template(
                messages,
                add_generation_prompt=True,
                tokenize=True,
                return_dict=True,
                return_tensors="pt",
                enable_thinking=False,  # Qwen3-style templates; ignored by others
            )
        try:
            # no chat template: OCR models such as GOT-OCR2 build their own prompt from the image
            return processor(images=image, return_tensors="pt")
        except (ValueError, TypeError):
            return processor(images=image, text=self.prompt, return_tensors="pt")

    def __call__(self, image) -> str:
        model, processor = self._load()
        image = image.convert("RGB") if getattr(image, "mode", "RGB") != "RGB" else image
        if self.runner == "infer":
            return self._infer(model, processor, image)
        import torch

        inputs = self._inputs(processor, image)
        inputs = {
            k: (v.to(model.device, dtype=model.dtype) if v.is_floating_point() else v.to(model.device))
            if hasattr(v, "to")
            else v
            for k, v in dict(inputs).items()
        }
        gen = dict(max_new_tokens=self.max_new_tokens, do_sample=False)
        stop = _STOP_STRINGS.get(getattr(model.config, "model_type", ""))
        if stop:
            gen.update(stop_strings=stop, tokenizer=processor.tokenizer)
        with torch.inference_mode():
            out = model.generate(**inputs, **gen)
        new = out[:, inputs["input_ids"].shape[1] :]
        return _clean(processor.batch_decode(new, skip_special_tokens=True, clean_up_tokenization_spaces=False)[0])

    def _infer(self, model, tokenizer, image) -> str:
        import tempfile, os

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "page.png")
            image.save(path)
            out = model.infer(
                tokenizer, prompt=self.prompt, image_file=path, output_path=tmp, eval_mode=True, **self.infer_kwargs
            )
        return _clean(out or "")

    def __repr__(self) -> str:
        return f"<HFTranscriber {self.model_id}>"


def _clean(text) -> str:
    """Strip reasoning blocks and stray stop markers from a decoded generation."""
    text = _THINK.sub("", str(text))
    for marker in ("<|im_end|>", "<|endoftext|>", "<｜end▁of▁sentence｜>"):
        text = text.replace(marker, "")
    return "\n".join(line.rstrip() for line in text.strip().splitlines())


def text_to_words(text: str, page: int, conf: float, source: str) -> List[Word]:
    """Turn a transcript into page words without boxes."""
    words: List[Word] = []
    line, last_end = 0, 0
    for t in tokenize_output(text):
        line += text.count("\n", last_end, t.start)
        last_end = t.start
        words.append(Word(text=t.text, bbox=None, conf=conf, page=page, line=line, source=source))
    return words


class HFReader(Reader):
    """A Hugging Face model as the page reader.

    Gives text but no boxes, so overlays fall back to the nearest boxed word.
    Use ``conf`` to set how much its reading is trusted (default 0.85).
    """

    def __init__(self, model: str, conf: float = 0.85, **kwargs):
        self.transcriber = HFTranscriber(model, **kwargs)
        self.conf = conf
        self.name = f"hf:{self.transcriber.model_id}"

    def read(self, page: Page) -> List[Word]:
        return text_to_words(self.transcriber(page.image), page.index, self.conf, self.name)
