import os
import json
import re

# Candidate paths for the patterns file
CANDIDATE_PATHS = [
    "HI-Small_Patterns.txt",
    "data/HI-Small_Patterns.txt",
    os.path.join(os.path.dirname(__file__), "..", "HI-Small_Patterns.txt"),
    os.path.join(os.path.dirname(__file__), "..", "data", "HI-Small_Patterns.txt"),
]

patterns_file = next((p for p in CANDIDATE_PATHS if os.path.exists(p)), "HI-Small_Patterns.txt")
output_dir = "ml" if os.path.exists("ml") else os.path.dirname(__file__)
output_file = os.path.join(output_dir, "ground_truth_rings.json")

rings = []
current_ring = None

pattern_header_regex = re.compile(r"BEGIN LAUNDERING ATTEMPT - ([A-Z\-]+)")

try:
    with open(patterns_file, "r") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue

            match = pattern_header_regex.search(line)
            if match:
                current_ring = {
                    "pattern": match.group(1),
                    "transactions": []
                }
                continue

            if "END LAUNDERING ATTEMPT" in line:
                if current_ring and len(current_ring["transactions"]) > 0:
                    current_ring["first_tx_time"] = current_ring["transactions"][0]["timestamp"]
                    rings.append(current_ring)
                current_ring = None
                continue

            if current_ring:
                # Format: Timestamp, From Bank, Account, To Bank, Account.1, Amount, ...
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 6:
                    current_ring["transactions"].append({
                        "timestamp": parts[0],
                        "from_acct": f"{parts[1]}_{parts[2]}",
                        "to_acct": f"{parts[3]}_{parts[4]}",
                        "amount": float(parts[5])
                    })

    with open(output_file, "w") as out:
        json.dump(rings, out, indent=2)

    print(f"Successfully extracted {len(rings)} ground truth laundering rings.")

except FileNotFoundError:
    print(f"Error: {patterns_file} not found. Please ensure it is in the project root.")
