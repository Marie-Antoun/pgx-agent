# PGx Agent – a small AI agent for precision medicine

You ask a clinical pharmacogenomics question in plain language. The agent (Claude) decides on its own which queries to run against the public **CPIC** database, reads the results, and writes a short summary that cites its source.

## How it works (what to explain in the interview)

1. **Tools**: two Python functions that query the CPIC API (`api.cpicpgx.org`):
   - `get_gene_drug_pairs`: which genes affect a drug, and how strong the evidence is (level A to D)
   - `get_recommendations`: CPIC dosing recommendations by phenotype (for example, poor metabolizer)
2. **Agent loop**: the model plans, calls a tool, reads the result, and decides the next step. It stops when it has enough to answer, or after 8 steps as a safety limit.
3. **Guardrails**: the model may answer only from the data it retrieved. It cites the guideline link and flags any missing data. Errors from the tools are passed back to the model rather than crashing the program.

## Run it on your laptop (Windows)

```
pip install -r requirements.txt
set ANTHROPIC_API_KEY=your_key_here
python pgx_agent.py
```

Ask your own question:

```
python pgx_agent.py "Patient is a CYP2D6 ultrarapid metabolizer prescribed codeine. Recommendation?"
```

Other examples to try: `TPMT` with azathioprine, `DPYD` with fluorouracil, `SLCO1B1` with simvastatin.

## Ideas to extend it (good to mention in the interview)

- Add a ClinPGx/PharmGKB tool for literature-based clinical annotations
- Input a patient's genotype (for example, CYP2C19 \*1/\*2) and convert it to a phenotype automatically
- Check a full medication list against a genotype panel
- Evaluate accuracy by comparing the agent's answers with the official CPIC tables

*For research and learning only. Not medical advice.*
