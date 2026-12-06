"""HFTranscriber input building and output decoding, with transformers mocked out (no downloads)."""

import sys
import types

import pytest
from PIL import Image

torch = pytest.importorskip("torch")

from openlens.readers import hf  # noqa: E402
from openlens.readers.hf import HFReader, HFTranscriber, resolve  # noqa: E402
from openlens.types import Page  # noqa: E402

PROMPT_IDS = [[1, 2, 3]]
NEW_IDS = [7, 8]


class FakeTokenizer:
    pass


class FakeProcessor:
    def __init__(self, chat_template):
        self.chat_template = chat_template
        self.tokenizer = FakeTokenizer()
        self.calls = []

    def _batch(self):
        return {"input_ids": torch.tensor(PROMPT_IDS), "pixel_values": torch.zeros(1, 3, 4, 4)}

    def apply_chat_template(self, messages, **kw):
        self.calls.append(("chat", messages, kw))
        return self._batch()

    def __call__(self, images=None, text=None, return_tensors=None):
        self.calls.append(("plain", images, text))
        return self._batch()

    def batch_decode(self, ids, skip_special_tokens=True, clean_up_tokenization_spaces=None):
        assert ids.tolist() == [NEW_IDS], "prompt tokens must be cut off before decoding"
        return [self.reply]


class FakeModel:
    def __init__(self, model_type):
        self.config = types.SimpleNamespace(model_type=model_type)
        self.device = torch.device("cpu")
        self.dtype = torch.float32
        self.gen_kwargs = None

    def to(self, device):
        return self

    def eval(self):
        return self

    def generate(self, **kw):
        self.gen_kwargs = kw
        return torch.tensor([PROMPT_IDS[0] + NEW_IDS])


@pytest.fixture
def fake_hf(monkeypatch):
    state = {}

    def install(model_type, chat_template, reply):
        proc = FakeProcessor(chat_template)
        proc.reply = reply
        model = FakeModel(model_type)
        loaded = {}

        def model_loader(model_id, **kw):
            loaded["model"] = (model_id, kw)
            return model

        def proc_loader(model_id, **kw):
            loaded["processor"] = (model_id, kw)
            return proc

        mod = types.ModuleType("transformers")
        mod.__version__ = "5.0.0"
        mod.AutoProcessor = types.SimpleNamespace(from_pretrained=proc_loader)
        mod.AutoModelForImageTextToText = types.SimpleNamespace(from_pretrained=model_loader)
        monkeypatch.setitem(sys.modules, "transformers", mod)
        monkeypatch.setattr(hf, "_LOADED", {})
        state.update(processor=proc, model=model, loaded=loaded)
        return state

    return install


def img():
    return Image.new("L", (32, 16), 255)


def test_chat_model_uses_template_and_greedy_decoding(fake_hf):
    st = fake_hf("qwen3_5", "{{ messages }}", "<think>\nhmm\n</think>\n\nInvoice No: 42\n")
    t = HFTranscriber("xiaomi-ocr", device="cpu", max_new_tokens=64)
    assert t(img()) == "Invoice No: 42"

    kind, messages, kw = st["processor"].calls[0]
    assert kind == "chat"
    content = messages[0]["content"]
    assert content[0]["type"] == "image" and content[0]["image"].mode == "RGB"
    assert content[1] == {"type": "text", "text": t.prompt}
    assert kw["add_generation_prompt"] and kw["return_dict"] and kw["enable_thinking"] is False

    gen = st["model"].gen_kwargs
    assert gen["do_sample"] is False and gen["max_new_tokens"] == 64
    assert "stop_strings" not in gen
    model_id, load_kw = st["loaded"]["model"]
    assert model_id == "xiaomi-research/Xiaomi-OCR-0"
    assert load_kw["dtype"] is torch.float32  # "auto" on CPU -> fp32
    assert gen["pixel_values"].dtype == torch.float32


def test_got_ocr2_passes_image_only_and_stops_at_im_end(fake_hf):
    st = fake_hf("got_ocr2", None, "INVOICE\nTotal: 129.00<|im_end|>")
    t = HFTranscriber("got-ocr2", device="cpu")
    assert t(img()) == "INVOICE\nTotal: 129.00"
    assert st["processor"].calls[0][0] == "plain"
    assert st["processor"].calls[0][2] is None  # GOT builds its own OCR prompt
    gen = st["model"].gen_kwargs
    assert gen["stop_strings"] == "<|im_end|>" and gen["tokenizer"] is st["processor"].tokenizer


def test_old_transformers_gets_torch_dtype(fake_hf):
    st = fake_hf("got_ocr2", None, "x")
    sys.modules["transformers"].__version__ = "4.50.1"
    HFTranscriber("got-ocr2", device="cpu", dtype="bfloat16")(img())
    load_kw = st["loaded"]["model"][1]
    assert "dtype" not in load_kw and load_kw["torch_dtype"] is torch.bfloat16


def test_reader_gives_unboxed_words(fake_hf):
    fake_hf("qwen2_5_vl", "tpl", "Total: 129.00\nThanks")
    r = HFReader("some/model", device="cpu")
    words = r.read(Page(index=0, image=img()))
    assert [w.text for w in words][-1] == "Thanks"
    assert all(w.bbox is None and w.source == "hf:some/model" for w in words)
    assert words[-1].line == 1


def test_presets():
    assert resolve("got-ocr2")["model"] == "stepfun-ai/GOT-OCR-2.0-hf"
    assert resolve("org/custom") == {"model": "org/custom"}
    ds = HFTranscriber("deepseek-ocr2")
    assert ds.runner == "infer" and ds.trust_remote_code and "<image>" in ds.prompt


def test_same_model_loads_once(fake_hf):
    st = fake_hf("got_ocr2", None, "x")
    a, b = HFTranscriber("got-ocr2", device="cpu"), HFTranscriber("stepfun-ai/GOT-OCR-2.0-hf", device="cpu")
    a(img())
    st["loaded"].clear()
    b(img())
    assert "model" not in st["loaded"]
