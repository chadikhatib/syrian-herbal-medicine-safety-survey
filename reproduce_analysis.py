#!/usr/bin/env python3
"""Reproduce the primary and sensitivity analyses for the Syrian herbal-medicine survey.

Input: the original Excel export (N=300) or an equivalent CSV export.
The script excludes respondents under 18 from the primary analytical sample,
then runs descriptive summaries and the four specified association tests.
Sparse-table Monte Carlo p-values use SciPy's conditional Patefield algorithm.
"""

from __future__ import annotations

import argparse
import platform
import re
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import scipy
from scipy.stats import chi2_contingency, fisher_exact, random_table

SEED = 20260415
REPLICATES = 10_000
PILOT_END = pd.Timestamp("2026-04-14").date()

COL = {
    "timestamp": "طابع زمني",
    "age": "2. الفئة العمرية",
    "education": "4. أعلى مستوى تعليمي",
    "health": "5. هل تعمل أو تدرس في مجال طبي أو صحي ؟",
    "interaction": "12. هل تعلم أن الأعشاب قد تتداخل مع بعض الأدوية وتسبب مشاكل صحية ؟",
    "natural_safe": '13. برأيك, هل "المنتج الطبيعي = آمن تماماً ولا يسبب أي أضرار"',
    "consult": "22. كم مرة تستخدم الأعشاب الطبية *دون استشارة طبيب أو صيدلاني*",
    "app": "29. إذا تم تطوير *تطبيق ذكي مجاني باللغة العربية* يعمل كمساعد منزلي يقدم معلومات علمية موثوقة عن الأعشاب السورية , هل ستستخدمه؟",
}

AGE_MINOR = "أقل من 18"
HEALTH_ORDER = ["نعم", "لا"]
INTERACTION_ORDER = ["نعم", "لا"]
EDUCATION_ORDER = ["أقل من الثانوية", "ثانوية", "بكالوريوس", "دراسات عليا"]
SAFETY_ORDER = ["أوافق بشدة", "أوافق", "محايد", "لا أوافق", "لا أوافق بشدة"]
CONSULT_ORDER = ["دائماً", "غالباً", "أحياناً", "نادراً", "أبداً"]
APP_ORDER = ["نعم بالتأكيد", "ربما", "ربما لا", "لا"]


def clean_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value).strip())


def load_data(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(path)
    suffix = path.suffix.lower()
    if suffix in {".xlsx", ".xls"}:
        df = pd.read_excel(path, dtype=str).fillna("")
    elif suffix == ".csv":
        try:
            df = pd.read_csv(path, dtype=str, encoding="utf-8-sig").fillna("")
        except UnicodeDecodeError:
            df = pd.read_csv(path, dtype=str, encoding="cp1256").fillna("")
    else:
        raise ValueError("Input must be an .xlsx, .xls, or .csv file")
    missing_cols = [c for c in COL.values() if c not in df.columns]
    if missing_cols:
        raise ValueError("Required columns are missing: " + "; ".join(missing_cols))
    return df


def prepare_samples(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, int, int]:
    age_col = COL["age"]
    minor_mask = raw[age_col].map(clean_text).eq(AGE_MINOR)
    eligible = raw.loc[~minor_mask].copy().reset_index(drop=True)
    eligible["_parsed_timestamp"] = pd.to_datetime(
        eligible[COL["timestamp"]], errors="coerce"
    )
    if eligible["_parsed_timestamp"].isna().any():
        raise ValueError("At least one eligible record has an unreadable timestamp")

    # Pilot records are defined by their documented collection dates (13–14 April).
    is_pilot = eligible["_parsed_timestamp"].dt.date.le(PILOT_END)
    pilot_n = int(is_pilot.sum())
    pilot_excluded = eligible.loc[~is_pilot].copy().reset_index(drop=True)

    # Identify exact duplicate response vectors, excluding only the timestamp.
    answer_cols = [c for c in raw.columns if c != COL["timestamp"]]
    groups: dict[tuple[str, ...], list[int]] = {}
    for i, row in eligible.iterrows():
        key = tuple(clean_text(row[c]) for c in answer_cols)
        groups.setdefault(key, []).append(i)
    duplicate_groups = [idxs for idxs in groups.values() if len(idxs) > 1]

    # For sensitivity only, retain the earliest record in each exact-match group.
    drop_idx: set[int] = set()
    for idxs in duplicate_groups:
        latest = max(idxs, key=lambda i: eligible.loc[i, "_parsed_timestamp"])
        drop_idx.add(latest)
    duplicate_excluded = eligible.drop(index=sorted(drop_idx)).copy().reset_index(drop=True)

    return eligible, duplicate_excluded, pilot_n, len(duplicate_groups)


def pct(n: int, denominator: int) -> str:
    return f"{n} ({100*n/denominator:.1f}%)"


def mc_patefield(table: pd.DataFrame, replicates: int | None = None, seed: int | None = None) -> float:
    if replicates is None:
        replicates = REPLICATES
    if seed is None:
        seed = SEED
    """Conditional Pearson chi-square Monte Carlo p-value with fixed margins."""
    observed = table.to_numpy(dtype=int)
    row_totals = observed.sum(axis=1)
    col_totals = observed.sum(axis=0)
    expected = np.outer(row_totals, col_totals) / observed.sum()
    observed_stat = chi2_contingency(observed, correction=False)[0]
    sims = random_table.rvs(
        row_totals,
        col_totals,
        size=replicates,
        random_state=np.random.default_rng(seed),
        method="patefield",
    )
    simulated_stats = np.sum((sims - expected) ** 2 / expected, axis=(1, 2))
    # Matches the empirical proportion convention used for the manuscript tables.
    return float(np.count_nonzero(simulated_stats >= observed_stat) / replicates)


def cramer_v(chi2: float, n: int, rows: int, cols: int) -> float:
    return float(np.sqrt(chi2 / (n * min(rows - 1, cols - 1))))


def make_table(
    data: pd.DataFrame,
    row_col: str,
    col_col: str,
    row_order: list[str] | None = None,
    col_order: list[str] | None = None,
) -> pd.DataFrame:
    table = pd.crosstab(data[row_col].map(clean_text), data[col_col].map(clean_text))
    if row_order is not None:
        table = table.reindex(index=row_order, fill_value=0)
    if col_order is not None:
        table = table.reindex(columns=col_order, fill_value=0)
    return table


def outcome_counts(data: pd.DataFrame) -> dict[str, Any]:
    n = len(data)
    aware = int(data[COL["interaction"]].map(clean_text).eq("نعم").sum())
    safe = int(data[COL["natural_safe"]].map(clean_text).isin(["أوافق", "أوافق بشدة"]).sum())
    app_definite = int(data[COL["app"]].map(clean_text).eq("نعم بالتأكيد").sum())
    consult_counts = data[COL["consult"]].map(clean_text).value_counts()
    consult = {cat: int(consult_counts.get(cat, 0)) for cat in CONSULT_ORDER}
    return {
        "N": n,
        "interaction_awareness": (aware, 100 * aware / n),
        "natural_safe_agree": (safe, 100 * safe / n),
        "consult_frequency": consult,
        "app_definitely": (app_definite, 100 * app_definite / n),
    }


def association_results(data: pd.DataFrame) -> list[dict[str, Any]]:
    specs = [
        ("Healthcare background × interaction awareness", COL["health"], COL["interaction"], HEALTH_ORDER, INTERACTION_ORDER, "2x2"),
        # Preserve pandas' sorted crosstab order for RxC tables so seeded Monte Carlo
        # estimates reproduce the manuscript's established table ordering.
        ("Educational level × natural-product safety response", COL["education"], COL["natural_safe"], None, None, "RxC"),
        ("Healthcare background × consultation frequency", COL["health"], COL["consult"], None, None, "RxC"),
        ("Healthcare background × hypothetical app willingness", COL["health"], COL["app"], None, None, "RxC"),
    ]
    results: list[dict[str, Any]] = []
    for label, row_col, col_col, rows, cols, kind in specs:
        table = make_table(data, row_col, col_col, rows, cols)
        if kind == "2x2":
            # Rows and columns are both ordered Yes, No, so this is health Yes/No by awareness Yes/No.
            a, b = int(table.iloc[0, 0]), int(table.iloc[0, 1])
            c, d = int(table.iloc[1, 0]), int(table.iloc[1, 1])
            yates_chi2, yates_p, dof, expected = chi2_contingency(table.to_numpy(), correction=True)
            pearson_chi2 = chi2_contingency(table.to_numpy(), correction=False)[0]
            odds_ratio, fisher_p = fisher_exact([[a, b], [c, d]], alternative="two-sided")
            se_log_or = np.sqrt(1/a + 1/b + 1/c + 1/d)
            ci = (
                float(np.exp(np.log(odds_ratio) - 1.96 * se_log_or)),
                float(np.exp(np.log(odds_ratio) + 1.96 * se_log_or)),
            )
            results.append({
                "association": label,
                "test": "Yates-corrected chi-square; Fisher exact additionally",
                "table": table,
                "chi2": float(yates_chi2),
                "df": int(dof),
                "asymptotic_p": float(yates_p),
                "fisher_p": float(fisher_p),
                "OR": float(odds_ratio),
                "OR_CI": ci,
                "Cramers_V": cramer_v(float(pearson_chi2), len(data), *table.shape),
                "expected_below_5": int(np.sum(expected < 5)),
                "expected_total": int(expected.size),
                "MC_p": None,
            })
        else:
            chi2, asymptotic_p, dof, expected = chi2_contingency(table.to_numpy(), correction=False)
            sparse = bool(np.any(expected < 5))
            mc = mc_patefield(table) if sparse else None
            results.append({
                "association": label,
                "test": "Pearson chi-square",
                "table": table,
                "chi2": float(chi2),
                "df": int(dof),
                "asymptotic_p": float(asymptotic_p),
                "fisher_p": None,
                "OR": None,
                "OR_CI": None,
                "Cramers_V": cramer_v(float(chi2), len(data), *table.shape),
                "expected_below_5": int(np.sum(expected < 5)),
                "expected_total": int(expected.size),
                "MC_p": mc,
            })
    return results


def format_associations(results: list[dict[str, Any]], label: str) -> list[str]:
    lines = [f"### {label}"]
    for r in results:
        line = (
            f"- {r['association']}: {r['test']}; chi-square={r['chi2']:.2f}, "
            f"df={r['df']}, asymptotic p={r['asymptotic_p']:.3f}"
        )
        if r["fisher_p"] is not None:
            line += (
                f"; Fisher p={r['fisher_p']:.3f}; OR={r['OR']:.2f} "
                f"(95% CI {r['OR_CI'][0]:.2f}–{r['OR_CI'][1]:.2f}); "
                f"Cramér’s V={r['Cramers_V']:.3f}"
            )
        else:
            line += f"; Cramér’s V={r['Cramers_V']:.3f}"
            if r["MC_p"] is not None:
                line += (
                    f"; Patefield Monte Carlo p={r['MC_p']:.3f} "
                    f"({r['expected_below_5']}/{r['expected_total']} expected cells <5)"
                )
            else:
                line += f"; no expected cells <5"
        lines.append(line)
    return lines


def format_descriptives(samples: list[tuple[str, pd.DataFrame]]) -> list[str]:
    lines = ["## Descriptive sensitivity outcomes", ""]
    lines.append("| Outcome | Primary | Duplicate-excluded | Pilot-excluded |")
    lines.append("|---|---:|---:|---:|")
    results = [(label, outcome_counts(data)) for label, data in samples]
    rows = [
        ("Awareness of potential herb–drug interactions", "interaction_awareness"),
        ("Agree/strongly agree that natural products are completely safe", "natural_safe_agree"),
        ("Would definitely use hypothetical Arabic-language app", "app_definitely"),
    ]
    for row_label, key in rows:
        vals = [pct(*res[key][0:1], res["N"]) for _, res in results]
        lines.append(f"| {row_label} | {vals[0]} | {vals[1]} | {vals[2]} |")
    lines.append("| Consultation frequency: Always | " + " | ".join(pct(res["consult_frequency"]["دائماً"], res["N"]) for _, res in results) + " |")
    lines.append("| Consultation frequency: Often | " + " | ".join(pct(res["consult_frequency"]["غالباً"], res["N"]) for _, res in results) + " |")
    lines.append("| Consultation frequency: Sometimes | " + " | ".join(pct(res["consult_frequency"]["أحياناً"], res["N"]) for _, res in results) + " |")
    lines.append("| Consultation frequency: Rarely | " + " | ".join(pct(res["consult_frequency"]["نادراً"], res["N"]) for _, res in results) + " |")
    lines.append("| Consultation frequency: Never | " + " | ".join(pct(res["consult_frequency"]["أبداً"], res["N"]) for _, res in results) + " |")
    return lines


def build_report(raw: pd.DataFrame, primary: pd.DataFrame, duplicate_excluded: pd.DataFrame,
                 pilot_excluded: pd.DataFrame, minor_n: int, pilot_n: int, duplicate_groups: int) -> str:
    n = len(primary)
    # Verify all analysis variables are complete; Q18 is conditional and Q30 optional/not analyzed.
    analysis_cols = [COL[k] for k in ["health", "education", "interaction", "natural_safe", "consult", "app"]]
    missing = {c: int(primary[c].map(clean_text).eq("").sum()) for c in analysis_cols}
    if any(missing.values()):
        raise ValueError(f"Missing data found in analysis variables: {missing}")

    samples = [
        ("Primary", primary),
        ("Duplicate-excluded", duplicate_excluded),
        ("Pilot-excluded", pilot_excluded),
    ]
    lines = [
        "# Analysis verification report",
        "",
        f"Input records: {len(raw)}; under-age exclusions: {minor_n}; primary analytical sample: {n}.",
        f"Eligible pilot records excluded in the pilot sensitivity analysis: {pilot_n}.",
        f"Exact duplicate-response groups found after age exclusion: {duplicate_groups}.",
        f"Runtime: Python {platform.python_version()}, pandas {pd.__version__}, NumPy {np.__version__}, SciPy {scipy.__version__}.",
        f"Patefield Monte Carlo replicates={REPLICATES}; seed={SEED}.",
        "Missing-value check: no missing responses in the closed-ended analysis variables listed above. Conditional Q18 and optional free-text Q30 are not among these analyses.",
        "",
    ]
    lines += format_descriptives(samples)
    for label, data in samples:
        lines.append("")
        lines += format_associations(association_results(data), f"Association tests: {label} (N={len(data)})")
    lines += [
        "",
        "The Patefield Monte Carlo p-values condition on both observed row and column margins. The fixed seed is reset for each sparse-table test so results are reproducible.",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    global REPLICATES, SEED
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="Raw Excel export (N=300) or analytical CSV")
    parser.add_argument("--output", type=Path, default=Path("analysis_verification.md"))
    parser.add_argument("--replicates", type=int, default=REPLICATES)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    if args.replicates <= 0:
        parser.error("--replicates must be positive")

    # Apply requested reproducibility settings globally for each test.
    REPLICATES = args.replicates
    SEED = args.seed

    raw = load_data(args.data)
    minor_n = int(raw[COL["age"]].map(clean_text).eq(AGE_MINOR).sum())
    primary, duplicate_excluded, pilot_n, duplicate_groups = prepare_samples(raw)
    pilot_mask = primary["_parsed_timestamp"].dt.date.le(PILOT_END)
    pilot_excluded = primary.loc[~pilot_mask].copy().reset_index(drop=True)

    report = build_report(raw, primary, duplicate_excluded, pilot_excluded, minor_n, pilot_n, duplicate_groups)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report, encoding="utf-8")
    print(report)
    print(f"Saved report to: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
