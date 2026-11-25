
import ast
import sys
from pathlib import Path
from collections import defaultdict

PRICES = {
    "gemini-3.1-flash-lite": {
        "input": 0.25,
        "output": 1.50,
        "cache_read": 0.025,
    },
    "gemini-4-argon": {
        "input": 2.00,
        "output": 10.00,
        "cache_read": 0.10,
    },
}

if len(sys.argv) != 2 or not sys.argv[1].isdigit():
    print("Użycie: python3 count_tokens.py <numer_logu>")
    sys.exit(1)

log_number = int(sys.argv[1])
log_path = Path(__file__).parent / "logs" / f"log_{log_number}.txt"

if not log_path.is_file():
    print(f"Nie znaleziono pliku: {log_path}")
    sys.exit(1)

usage = defaultdict(lambda: {
    "input": 0,
    "output": 0,
    "cache_read": 0
})

with log_path.open(encoding="utf-8") as f:
    for line in f:
        if "TOKENS:" not in line:
            continue

        entry = line.split("TOKENS:", 1)[1].strip()
        data = ast.literal_eval(entry)

        for model, tokens in data.items():
            usage[model]["input"] += tokens.get("input_tokens", 0)
            usage[model]["output"] += tokens.get("output_tokens", 0)
            usage[model]["cache_read"] += tokens.get(
                "input_token_details", {}
            ).get("cache_read", 0)

print(f"\nAnaliza pliku: {log_path.name}")

total_input = 0
total_output = 0
total_cache = 0
total_cost = 0

for model, tokens in usage.items():
    input_tokens = tokens["input"]
    output_tokens = tokens["output"]
    cache_read = tokens["cache_read"]
    input_no_cache = input_tokens - cache_read

    print(f"\nMODEL: {model}")
    print(f"Input:           {input_tokens:,}")
    print(f"Output:          {output_tokens:,}")
    print(f"Cache read:      {cache_read:,}")
    print(f"Input bez cache: {input_no_cache:,}")
    print(f"Total:           {input_tokens + output_tokens:,}")

    if model in PRICES:
        prices = PRICES[model]

        input_cost = input_no_cache * prices["input"] / 1_000_000
        output_cost = output_tokens * prices["output"] / 1_000_000
        cache_cost = cache_read * prices["cache_read"] / 1_000_000

        model_cost = input_cost + output_cost + cache_cost

        print(f"\nKoszt input:     ${input_cost:.6f}")
        print(f"Koszt output:    ${output_cost:.6f}")
        print(f"Koszt cache:     ${cache_cost:.6f}")
        print(f"KOSZT MODELU:    ${model_cost:.6f}")

        total_cost += model_cost
    else:
        print("\nBrak cennika dla tego modelu!")

    total_input += input_tokens
    total_output += output_tokens
    total_cache += cache_read

print("\n--- PODSUMOWANIE ---")
print(f"Input:           {total_input:,}")
print(f"Output:          {total_output:,}")
print(f"Cache read:      {total_cache:,}")
print(f"Input bez cache: {total_input - total_cache:,}")
print(f"Total:           {total_input + total_output:,}")
print(f"\nSZACOWANY KOSZT ŁĄCZNY: ${total_cost:.6f} USD")
