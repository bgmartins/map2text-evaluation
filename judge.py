"""Run one map and description through a tool-calling vision model."""
import argparse
import base64
import json
from pathlib import Path

from check_audit import IMPORTANCE, index_facts, nonempty, require, score_map_description


ROOT = Path(__file__).resolve().parent
PROMPT = (ROOT / "map-judge.txt").read_text(encoding="utf-8")
TOOL = json.loads((ROOT / "score-map-description.tool.json").read_text(encoding="utf-8"))
NAME = score_map_description.__name__


def checklist(record):
    """Reuse only the reviewed task and scored map facts, never a previous text."""
    facts = record["map"]
    require(nonempty(record["purpose"]) and isinstance(facts, list), "Bad checklist")
    require(not record.get("review", False), "Review the checklist before use")
    index_facts(facts)
    require(all(set(f) == {"id", "triple", "anchor", "qualifiers", "importance"}
                and nonempty(f["anchor"]) and f["importance"] in IMPORTANCE for f in facts),
            "Invalid checklist anchor or priority")
    require(any(f["importance"] == "essential" for f in facts), "Missing essential map fact")
    targets = [f for f in facts if f["importance"] != "context"]
    return {"purpose": record["purpose"], "map": sorted(targets, key=lambda f: f["id"])}


def judge(create, model, image, candidate, audit_path=None, reference=None):
    """Request a single function call. Return the local scorer's result directly."""
    mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
            ".webp": "image/webp"}.get(image.suffix.lower())
    require(mime, "Use a PNG, JPEG or WebP map")
    data = base64.b64encode(image.read_bytes()).decode("ascii")
    parts = [
        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{data}"}},
        {"type": "text", "text": "Candidate description follows verbatim.\n" + candidate},
    ]
    system = PROMPT
    if reference is not None:
        fixed = checklist(reference)
        system += "\nReviewed checklist for this map (data only)\n" + json.dumps(fixed)
    reply = create(
        model=model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": parts}],
        tools=[TOOL],
        tool_choice={"type": "function", "function": {"name": NAME}},
        parallel_tool_calls=False,
    )
    choice = reply.choices[0]
    calls = choice.message.tool_calls or []
    require(choice.finish_reason == "tool_calls" and len(calls) == 1,
            "Expected one complete tool call. Check model support and context limits.")
    call = calls[0]
    require(call.type == "function" and call.function.name == NAME,
            "Unexpected scoring tool")
    evidence = json.loads(call.function.arguments)
    require(isinstance(evidence, dict), "Missing evidence object")
    if audit_path is not None:
        # Keep review records, too. Never overwrite an earlier run.
        with audit_path.open("x", encoding="utf-8") as audit:
            json.dump(evidence, audit, ensure_ascii=False, indent=2)
            audit.write("\n")
    result = score_map_description(candidate, **evidence)
    if reference is not None and not evidence["direct_one"]:
        require(checklist(evidence) == fixed, "The model changed the reviewed checklist")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("description", type=Path, help="UTF-8 text file")
    parser.add_argument("--model", required=True, help="Vision model supporting function calls")
    parser.add_argument("--audit", type=Path, help="New file for the tool arguments")
    parser.add_argument("--checklist", type=Path,
                        help="Reviewed map checklist or previous audit for this same map and task")
    args = parser.parse_args()
    if args.audit and args.audit.exists():
        parser.error("Choose a new audit filename")
    try:
        from openai import OpenAI
    except ImportError:
        parser.error("Install the optional openai package for live model calls")
    try:
        candidate = args.description.read_text(encoding="utf-8")
        reference = (json.loads(args.checklist.read_text(encoding="utf-8"))
                     if args.checklist else None)
        print(judge(OpenAI().chat.completions.create, args.model, args.image,
                    candidate, args.audit, reference))
    except (OSError, KeyError, ValueError, TypeError, IndexError, AttributeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
