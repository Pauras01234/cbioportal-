"""Load the TCGA LUAD study files from cBioPortal into a SQLite database.

Uses only Python's standard library (csv + sqlite3), so there is nothing to install.

1. Download and unzip the study into the Data folder:
   https://cbioportal-datahub.s3.amazonaws.com/luad_tcga.tar.gz
2. Run:  python load_data.py
"""
import csv
import os
import sqlite3
import statistics
import sys

from db_config import DB_PATH

DATA_DIR = os.getenv("CBIO_DATA_DIR", os.path.join(os.path.dirname(__file__), "Data", "luad_tcga"))
MRNA_FILES = ["data_mrna_seq_v2_rsem.txt", "data_RNA_Seq_v2_expression_median.txt"]

csv.field_size_limit(10_000_000)  # mRNA files have very wide rows


def read_tsv(name):
    """Yield each row as a dict. cBioPortal files start with '#' metadata lines, which we skip."""
    path = os.path.join(DATA_DIR, name)
    if not os.path.exists(path):
        sys.exit(f"Missing {path}. Download and unzip the study into {DATA_DIR} first.")
    with open(path, encoding="utf-8", newline="") as f:
        lines = (line for line in f if not line.startswith("#"))
        yield from csv.DictReader(lines, delimiter="\t")


def to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None  # blanks, "NA", "[Not Available]" -> missing


def load_mutations():
    rows = []
    for r in read_tsv("data_mutations.txt"):
        gene = (r.get("Hugo_Symbol") or "").strip()
        if gene:
            # TCGA sample barcode -> patient id = first 12 characters (TCGA-XX-XXXX)
            rows.append((r["Tumor_Sample_Barcode"][:12], gene, r.get("Variant_Classification")))
    return rows


def load_clinical():
    rows = []
    for r in read_tsv("data_clinical_patient.txt"):
        stage = (r.get("AJCC_PATHOLOGIC_TUMOR_STAGE") or r.get("TUMOR_STAGE") or "").strip()
        if not stage or stage.startswith("["):  # e.g. "[Not Available]"
            stage = "Unknown"
        rows.append((r["PATIENT_ID"], to_float(r.get("AGE")), stage))
    return rows


def load_mrna():
    name = next((f for f in MRNA_FILES if os.path.exists(os.path.join(DATA_DIR, f))), None)
    if name is None:
        print("No mRNA file found, skipping expression table.")
        return []
    rows, seen = [], set()
    for r in read_tsv(name):
        gene = (r.pop("Hugo_Symbol", "") or "").strip()
        r.pop("Entrez_Gene_Id", None)
        values = [v for v in map(to_float, r.values()) if v is not None]
        if gene and values and gene not in seen:
            seen.add(gene)
            rows.append((gene, statistics.median(values)))  # one value per gene: median across samples
    return rows


def write_table(cur, name, ddl, columns, rows):
    cur.execute(f"DROP TABLE IF EXISTS {name}")
    cur.execute(ddl)
    marks = ", ".join(["?"] * len(columns))
    cur.executemany(f"INSERT INTO {name} ({', '.join(columns)}) VALUES ({marks})", rows)
    print(f"  {name}: {len(rows):,} rows")


def main():
    mutations, clinical, mrna = load_mutations(), load_clinical(), load_mrna()
    cn = sqlite3.connect(DB_PATH)
    cur = cn.cursor()
    print("Loading into", DB_PATH)
    write_table(cur, "mutations",
                "CREATE TABLE mutations (patient_id TEXT, gene TEXT, mutation_type TEXT)",
                ["patient_id", "gene", "mutation_type"], mutations)
    cur.execute("CREATE INDEX idx_mut_gene ON mutations (gene)")
    write_table(cur, "clinical_patient",
                "CREATE TABLE clinical_patient (patient_id TEXT, age_at_diagnosis REAL, tumor_stage TEXT)",
                ["patient_id", "age_at_diagnosis", "tumor_stage"], clinical)
    write_table(cur, "mrna_expression",
                "CREATE TABLE mrna_expression (gene TEXT, expression_value REAL)",
                ["gene", "expression_value"], mrna)
    cur.execute("CREATE INDEX idx_mrna_gene ON mrna_expression (gene)")
    cn.commit()
    cn.close()
    print("Done.")


if __name__ == "__main__":
    main()
