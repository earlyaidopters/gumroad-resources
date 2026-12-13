import sys, json
from pathlib import Path
sys.path.insert(0, __import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "..", "..", "..", "..", "emergent_parity"))
from transformers import AutoTokenizer
tok = AutoTokenizer.from_pretrained("Qwen/Qwen3-1.7B", revision="70d244cc86ccca08cf5af4e1e306ecf908b1ad5e", local_files_only=True)
def show(s):
    ids = tok.encode(s, add_special_tokens=False)
    print(repr(s), '->', ids, [tok.decode([i]) for i in ids])
for s in ["PARITY", ":", " 0", " 1", "0", "1", "EVEN", "ODD", " EVEN", " ODD", "Even", "Odd", "even", "odd", "<|im_start|>", "<|im_end|>", "<think>", "</think>", "\n", "\n\n", " ", "PARITY:", "PARITY: 1 0 1 1"]:
    show(s)
for p in ["PARITY: 1 0 1 1 0 1 0 1 1 0 1 1", "What is 17 multiplied by 24?"]:
    s = tok.apply_chat_template([{"role": "user", "content": p}], tokenize=False, add_generation_prompt=True, enable_thinking=False)
    print(repr(s))
    ids = tok.encode(s, add_special_tokens=False)
    print(len(ids), ids)
    print([tok.decode([i]) for i in ids])
print("eos", tok.eos_token, tok.eos_token_id, "pad", tok.pad_token, tok.pad_token_id, "bos", tok.bos_token)
print("vocab size", len(tok))
