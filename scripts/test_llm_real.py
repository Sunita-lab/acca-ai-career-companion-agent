from src.llm import ask_llm, PRIMARY_MODEL

print("Primary model:", PRIMARY_MODEL)
print(ask_llm("Reply with exactly one word: hello"))