import importlib.util
import json
from pathlib import Path

import anthropic

SKILLS = Path("skills")
client = anthropic.Anthropic()  # reads your API key from the environment


def load_enabled_skills():
    tools, handlers, notes = [], {}, []
    for folder in SKILLS.iterdir():
        card = folder / "skill.json"
        if not card.exists():
            continue
        meta = json.loads(card.read_text())
        if not meta.get("enabled"):
            continue  # switch is off, skip this card
        notes.append(meta["instructions"])
        spec = importlib.util.spec_from_file_location("h", folder / "handler.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for tool in meta["tools"]:
            tools.append({k: tool[k] for k in ("name", "description", "input_schema")})
            handlers[tool["name"]] = module
    return tools, handlers, notes


def ask_robo(question):
    tools, handlers, notes = load_enabled_skills()
    system = "You are Robo, a helpful assistant.\n" + "\n".join(notes)
    messages = [{"role": "user", "content": question}]

    while True:
        response = client.messages.create(
            model="claude-haiku-5-5",
            max_tokens=1024,
            system=system,
            tools=tools,
            messages=messages,
        )
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason != "tool_use":
            return "".join(b.text for b in response.content if b.type == "text")

        results = []
        for block in response.content:
            if block.type == "tool_use":
                output = handlers[block.name].run(block.name, block.input)
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": output})
        messages.append({"role": "user", "content": results})


if __name__ == "__main__":
    print(ask_robo("How many words are in this sentence: the cat sat on the mat"))
