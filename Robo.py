import importlib.util
import json
import logging
import sys
from pathlib import Path

import anthropic

ROOT = Path(__file__).parent
SKILLS = ROOT / "skills"
SETTINGS = json.loads((ROOT / "settings.json").read_text())

logging.basicConfig(
    filename=ROOT / SETTINGS["log_file"],
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("robo")
client = anthropic.Anthropic()  # reads your API key from the environment


def load_enabled_skills():
    tools, handlers, notes = [], {}, []
    for folder in sorted(SKILLS.iterdir()):
        card = folder / "skill.json"
        if not card.exists():
            continue
        try:
            meta = json.loads(card.read_text())
            if not meta.get("enabled"):
                log.info("skill %s is off, skipping", folder.name)
                continue
            spec = importlib.util.spec_from_file_location(
                f"skill_{folder.name}", folder / "handler.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            for tool in meta["tools"]:
                tools.append({k: tool[k] for k in ("name", "description", "input_schema")})
                handlers[tool["name"]] = module
            notes.append(meta["instructions"])
            log.info("loaded skill %s", folder.name)
        except Exception as e:
            # A broken skill is skipped, so the rest of Robo keeps working
            log.error("skill %s failed to load: %s", folder.name, e)
    return tools, handlers, notes


def run_tool(handlers, name, args):
    try:
        return str(handlers[name].run(name, args)), False
    except Exception as e:
        log.error("tool %s failed: %s", name, e)
        return f"Error: {e}", True


def ask_robo(question):
    tools, handlers, notes = load_enabled_skills()
    system = "You are Robo, a helpful assistant.\n" + "\n".join(notes)
    messages = [{"role": "user", "content": question}]
    log.info("question: %s", question)

    for step in range(1, SETTINGS["max_steps"] + 1):
        kwargs = {
            "model": SETTINGS["model"],
            "max_tokens": SETTINGS["max_tokens"],
            "system": system,
            "messages": messages,
        }
        if tools:
            kwargs["tools"] = tools
        response = client.messages.create(**kwargs)
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason != "tool_use":
            answer = "".join(b.text for b in response.content if b.type == "text")
            log.info("answered after %d step(s): %s", step, answer)
            return answer

        results = []
        for block in response.content:
            if block.type == "tool_use":
                output, is_error = run_tool(handlers, block.name, block.input)
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": output,
                    "is_error": is_error,
                })
        messages.append({"role": "user", "content": results})

    log.warning("stopped: reached step limit of %d", SETTINGS["max_steps"])
    return "Robo stopped because it reached its step limit."


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "How many words are in this sentence: the cat sat on the mat"
    print(ask_robo(question))
