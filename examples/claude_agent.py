"""A Claude agent that reads a document through openlens and checks itself.

    pip install "openlens[agent]" anthropic
    ant auth login            # or set ANTHROPIC_API_KEY
    python examples/claude_agent.py invoice.pdf "What is the total due and when is it payable?"

Claude gets openlens's tools (read_document, find_text, check_fields, check_answer,
zoom, ...). The system prompt tells it to verify before answering; tool results
come back as compact JSON with page, line id and box, and `zoom` returns the crop
as an image so Claude can look closer.
"""

import base64
import json
import sys

import anthropic

from openlens import tools

SYSTEM = (
    "You answer questions about a document using the openlens tools. Read it with read_document "
    "and cite line ids like [p1:l4]. Before you answer, run check_answer on your draft (or "
    "check_fields on extracted values). If the verdict is 'fix', correct the draft from the "
    "evidence (page_value / nearest), zoom if unsure, and check again. Never state a number, date "
    "or ID the page does not support."
)


def run_tool(name: str, args: dict) -> list:
    """Run one openlens tool and turn its result into tool_result content blocks."""
    out = tools.call(name, args)
    content = []
    png = out.pop("image_png_base64", None)
    if png:
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": png}})
    content.append({"type": "text", "text": json.dumps(out, ensure_ascii=False)})
    return content


def ask(file: str, question: str) -> str:
    client = anthropic.Anthropic()
    messages = [{"role": "user", "content": f"Document: {file}\n\n{question}"}]
    for _ in range(12):
        response = client.beta.messages.create(
            model="claude-opus-5-5",
            max_tokens=16000,
            system=SYSTEM,
            tools=tools.anthropic(),
            messages=messages,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if response.stop_reason == "refusal":
            return "The model declined this request."
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason != "tool_use":
            return "".join(b.text for b in response.content if b.type == "text")
        results = []
        for block in response.content:
            if block.type == "tool_use":
                content = run_tool(block.name, dict(block.input))
                is_error = "error" in json.loads(content[-1]["text"])
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": content, "is_error": is_error})
        messages.append({"role": "user", "content": results})  # all results in one message
    return "Stopped after 12 turns."


if __name__ == "__main__":
    print(ask(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "Summarize this document with citations."))
