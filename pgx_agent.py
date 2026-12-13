"""
pgx_agent.py - A small AI agent for pharmacogenomics (precision medicine).

You ask a question in plain language, for example:
    "My patient is a CYP2C19 poor metabolizer and needs clopidogrel. What should we do?"

The agent (Claude) decides by itself which database queries to run,
calls the public CPIC database (Clinical Pharmacogenetics Implementation
Consortium, https://cpicpgx.org), reads the results, and writes a short
clinical summary with its sources.

Author: Marie Antoun
"""

import json
import os
import sys

import requests

CPIC_API = "https://api.cpicpgx.org/v1"
MODEL = os.environ.get("PGX_MODEL", "claude-sonnet-5-5")
MAX_ROWS = 15          # keep tool results short so the model stays focused
MAX_STEPS = 8          # safety limit on the agent loop

# ---------------------------------------------------------------------------
# 1. TOOLS: plain Python functions that query the CPIC database
# ---------------------------------------------------------------------------

def _get(endpoint, params):
    """Call the CPIC API (PostgREST) and return a list of rows."""
    r = requests.get(f"{CPIC_API}/{endpoint}", params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def _keep(row, fields):
    """Keep only the useful fields of a row."""
    return {k: row.get(k) for k in fields if row.get(k) not in (None, "", [], {})}


def get_gene_drug_pairs(gene=None, drug=None):
    """List known gene-drug pairs with their CPIC evidence level."""
    if not gene and not drug:
        return {"error": "Give a gene or a drug."}
    params = {"select": "*", "order": "cpiclevel.asc", "limit": MAX_ROWS}
    if gene:
        params["genesymbol"] = f"eq.{gene.strip().upper()}"
    if drug:
        params["drugname"] = f"eq.{drug.strip().lower()}"
    rows = _get("pair_view", params)
    fields = ["genesymbol", "drugname", "cpiclevel", "pgkbcalevel",
              "pgxtesting", "guidelinename", "guidelineurl"]
    return {"count": len(rows), "pairs": [_keep(r, fields) for r in rows]}


def get_recommendations(drug, phenotype=None):
    """Get CPIC dosing recommendations for a drug, optionally for one phenotype
    (e.g. 'Poor Metabolizer')."""
    params = {"select": "*", "drugname": f"eq.{drug.strip().lower()}"}
    rows = _get("recommendation_view", params)
    if phenotype:
        p = phenotype.lower()
        rows = [r for r in rows if p in json.dumps(r.get("phenotypes", {})).lower()]
    fields = ["drugname", "guidelinename", "phenotypes", "activityscore",
              "implications", "drugrecommendation", "classification", "population"]
    return {"count": len(rows), "recommendations": [_keep(r, fields) for r in rows[:MAX_ROWS]]}


TOOLS = {
    "get_gene_drug_pairs": get_gene_drug_pairs,
    "get_recommendations": get_recommendations,
}

# Descriptions the model reads to decide which tool to call
TOOL_SPECS = [
    {
        "name": "get_gene_drug_pairs",
        "description": "List gene-drug pairs from the CPIC database with their "
                       "evidence level (A = strongest) and guideline link. "
                       "Use it to find which genes affect a drug, or which drugs a gene affects.",
        "input_schema": {
            "type": "object",
            "properties": {
                "gene": {"type": "string", "description": "Gene symbol, e.g. CYP2C19"},
                "drug": {"type": "string", "description": "Drug name, e.g. clopidogrel"},
            },
        },
    },
    {
        "name": "get_recommendations",
        "description": "Get CPIC clinical dosing recommendations for a drug, "
                       "optionally filtered by phenotype (e.g. 'Poor Metabolizer').",
        "input_schema": {
            "type": "object",
            "properties": {
                "drug": {"type": "string"},
                "phenotype": {"type": "string"},
            },
            "required": ["drug"],
        },
    },
]

SYSTEM = (
    "You are a pharmacogenomics research assistant. Answer ONLY from the CPIC "
    "data returned by your tools; never invent recommendations. First find the "
    "relevant gene-drug pair, then get the recommendations. Finish with: "
    "1) a 3-5 sentence clinical summary, 2) the CPIC evidence level, "
    "3) the guideline link as source. If the data is missing, say so. "
    "Add: 'For research purposes only - not medical advice.'"
)

# ---------------------------------------------------------------------------
# 2. THE AGENT LOOP: the model plans, calls tools, reads results, repeats
# ---------------------------------------------------------------------------

def run_tool(name, args):
    try:
        return TOOLS[name](**args)
    except Exception as e:                      # report errors to the model
        return {"error": f"{type(e).__name__}: {e}"}


def run_agent(question, client, verbose=True):
    messages = [{"role": "user", "content": question}]
    for step in range(1, MAX_STEPS + 1):
        response = client.messages.create(
            model=MODEL, max_tokens=1500, system=SYSTEM,
            tools=TOOL_SPECS, messages=messages,
        )
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason != "tool_use":   # the model has its final answer
            return "".join(b.text for b in response.content if b.type == "text")

        results = []
        for block in response.content:
            if block.type == "tool_use":
                if verbose:
                    print(f"  [step {step}] calling {block.name}({block.input})")
                output = run_tool(block.name, block.input)
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": json.dumps(output)[:8000],
                })
        messages.append({"role": "user", "content": results})
    return "Stopped: too many steps."


def main():
    import anthropic                            # pip install anthropic
    client = anthropic.Anthropic()              # reads ANTHROPIC_API_KEY
    question = " ".join(sys.argv[1:]) or (
        "My patient is a CYP2C19 poor metabolizer and needs clopidogrel "
        "after a stent. What does the evidence recommend?"
    )
    print(f"\nQuestion: {question}\n")
    print(run_agent(question, client))


if __name__ == "__main__":
    main()
