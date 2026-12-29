def run(tool_name, args):
    if tool_name == "count_words":
        return str(len(args["text"].split()))
    raise ValueError(f"Unknown tool: {tool_name}")
