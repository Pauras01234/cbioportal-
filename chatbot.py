"""cBioPortal LUAD chatbot: run this file to start.

    python chatbot.py --model <model-name-from-LM-Studio>
"""
import argparse

from llm_handler import DEFAULT_MODEL, handle_query


def main():
    parser = argparse.ArgumentParser(description="cBioPortal LUAD chatbot")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Model name as shown in LM Studio")
    parser.add_argument("--timeout", type=int, default=180, help="LLM timeout in seconds")
    args = parser.parse_args()

    print("🧬 cBioPortal LUAD Chatbot. Type a question, or 'quit' to exit.\n")
    while True:
        raw = input("> ")
        if raw.lower().startswith(("quit", "exit")):
            break
        print(handle_query(raw, args.model, args.timeout), "\n")


if __name__ == "__main__":
    main()
