#!/usr/bin/env python3
"""
Reproducible analysis script for the Syrian herbal-medicine survey (N=287).
Last updated: 24 November 2026.

Input:
  - Cleaned analytic CSV (expected N=287; under-18 records already excluded), or
  - Original Google Forms CSV/XLSX export (the script excludes records whose
    age category is "أقل من 18").

Supported input formats: .csv and .xlsx. Legacy .xls is intentionally not
claimed as supported so the dependency set remains explicit and reproducible.

Outputs:
  - Markdown verification report containing:
      * sample and sensitivity-sample checks;
      * descriptive outcomes used in the manuscript;
      * four association analyses (primary and sensitivity samples);
      * Figure 2 subgroup indicator checks (Fig 2 in the revised manuscript);
      * Descriptive indicators reported in the main text (Q6–Q9, Q22, Q23, Q29);
      * Q28 respondent-level recoding;
      * Q17/Q18 conditional descriptive checks;
      * Q23 option-level counts and transparent overlap/write-in accounting.
  - Q30 is deliberately not subjected to automated thematic coding. It is
    counted only as blank/nonblank; qualitative interpretation belongs in
    the manuscript/appendix and must reflect a documented manual process.

Reproducibility:
  Patefield Monte-Carlo replicates = 10,000
  Fixed seed = 20260415

The script does not modify the input dataset.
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
AGE_MINOR = "أقل من 18"

# Exact question headers in the supplied anonymized analytic dataset.
COL = {
    "timestamp": "طابع زمني",
    "age": "2. الفئة العمرية",
    "education": "4. أعلى مستوى تعليمي",
    "health": "5. هل تعمل أو تدرس في مجال طبي أو صحي ؟",
    "interaction": "12. هل تعلم أن الأعشاب قد تتداخل مع بعض الأدوية وتسبب مشاكل صحية ؟",
    "q6": "6. هل سبق لك استخدام الأعشاب الطبية لعلاج أي حالة صحية ؟",
    "q7": "7. عندما تمرض, ما الخيار الذي تلجأ إليه أولاً ؟ (يمكن الاختيار اكثر من اجابة)",
    "q8": "8. هل تقرأ أو تسأل أو تبحث عن الأعشاب التي تريد استخدامها قبل الاستعمال ؟",
    "q9": "9. ما العامل الأهم عند اختيارك للأعشاب ؟",
    "q23": "23. هل سبق أن شعرت بأي أعراض جانبية بعد استخدام أعشاب طبية ؟ (يمكن اختيار اكثر من اجابة)",
    "q21": "21. هل تعتقد أن الإفراط في استخدام الأعشاب الطبية قد يسبب ضرراً للكبد أو الكلى ؟",
    "q26": "26. هل تعلم أو سمعت بوجود أعشاب طبية منشطة أو مهدئة للجهاز العصبي قد تسبب الإدمان أو الاعتماد عليها عند الاستخدام المطول ؟",
    "natural_safe": '13. برأيك, هل "المنتج الطبيعي = آمن تماماً ولا يسبب أي أضرار"',
    "consult": "22. كم مرة تستخدم الأعشاب الطبية *دون استشارة طبيب أو صيدلاني*",
    "app": "29. إذا تم تطوير *تطبيق ذكي مجاني باللغة العربية* يعمل كمساعد منزلي يقدم معلومات علمية موثوقة عن الأعشاب السورية , هل ستستخدمه؟",
    "q17": "17. هل سبق لك استخدام أعشاب طبية بغرض التنحيف أو إنقاص الوزن ؟",
    "q18": "18. أي من هذه الأعشاب استخدمتها للتنحيف؟(يمكن الإجابة على أكثر من خيار)",
    "q28": "28. برأيك , ماهو السبب الرئيسي لانتشار الوصفات العشبية الخاطئة أو الخطرة على وسائل التواصل الاجتماعي ؟ (يمكن اختيار اكثر من اجابة)",
    "q30": "30. هل لديك أي اقتراحات أو ملاحظات إضافية حول  استخدام الأعشاب الطبية في سوريا ؟",
}

HEALTH_ORDER = ["نعم", "لا"]
INTERACTION_ORDER = ["نعم", "لا"]
EDUCATION_ORDER = ["أقل من الثانوية", "ثانوية", "بكالوريوس", "دراسات عليا"]
SAFETY_ORDER = ["أوافق بشدة", "أوافق", "محايد", "لا أوافق", "لا أوافق بشدة"]
CONSULT_ORDER = ["دائماً", "غالباً", "أحياناً", "نادراً", "أبداً"]
APP_ORDER = ["نعم بالتأكيد", "ربما", "ربما لا", "لا"]

Q28_OPTIONS = {
    "قلة الرقابة على المحتوى": "Lack of content regulation",
    "رغبة الناس في حلول سريعة ورخيصة": "Desire for quick and inexpensive solutions",
    "عدم وعي المستخدمين بالمخاطر": "Limited user awareness of risks",
    "انتشار الموروث الشعبي الخاطئ": "Spread of erroneous folk traditions",
}
Q28_ALL = "كل ما سبق"


def clean_text(value: Any) -> str:
    if pd.isna(value):
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def normalized_header(value: Any) -> str:
    """Normalize harmless whitespace/punctuation differences in column names."""
    s = clean_text(value)
    s = s.replace("؟", "?").replace("،", ",")
    s = re.sub(r"\s+", " ", s)
    return s.strip(" ,")


def resolve_column(df: pd.DataFrame, expected: str) -> str:
    target = normalized_header(expected)
    matches = [c for c in df.columns if normalized_header(c) == target]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        raise ValueError(f"Ambiguous column match for {expected!r}: {matches}")
    raise ValueError(
        f"Required column not found: {expected!r}. "
        "No approximate substring match was accepted."
    )


def load_data(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(path)
    suffix = path.suffix.lower()
    if suffix == ".xlsx":
        df = pd.read_excel(path, dtype=str, engine="openpyxl").fillna("")
    elif suffix == ".csv":
        try:
            df = pd.read_csv(path, dtype=str, encoding="utf-8-sig").fillna("")
        except UnicodeDecodeError:
            df = pd.read_csv(path, dtype=str, encoding="cp1256").fillna("")
    else:
        raise ValueError("Input must be .csv or .xlsx")

    resolved = {key: resolve_column(df, expected) for key, expected in COL.items()}
    # Return a local mapping; do not mutate global column definitions.
    df.attrs["resolved_columns"] = resolved
    return df


def columns(df: pd.DataFrame) -> dict[str, str]:
    return df.attrs["resolved_columns"]


def prepare_samples(
    raw: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, int, int, int, str]:
    c = columns(raw)
    minor_mask = raw[c["age"]].map(clean_text).eq(AGE_MINOR)
    minor_n = int(minor_mask.sum())

    if minor_n:
        mode = "raw"
        eligible = raw.loc[~minor_mask].copy().reset_index(drop=True)
    else:
        mode = "clean"
        eligible = raw.copy().reset_index(drop=True)

    parsed = pd.to_datetime(eligible[c["timestamp"]], errors="coerce")
    if parsed.isna().any():
        bad = int(parsed.isna().sum())
        raise ValueError(f"{bad} eligible record(s) have unreadable timestamps.")
    eligible["_parsed_timestamp"] = parsed

    pilot_mask = eligible["_parsed_timestamp"].dt.date.le(PILOT_END)
    pilot_n = int(pilot_mask.sum())

    # Exact matching responses are identified using all survey answer columns,
    # excluding timestamp. Keep the earliest timestamp within each matching group.
    answer_cols = [col for col in raw.columns if col != c["timestamp"]]
    duplicate_groups: dict[tuple[str, ...], list[int]] = {}
    for i, row in eligible.iterrows():
        key = tuple(clean_text(row[col]) for col in answer_cols)
        duplicate_groups.setdefault(key, []).append(i)

    duplicate_sets = [idxs for idxs in duplicate_groups.values() if len(idxs) > 1]
    drop_idx: set[int] = set()
    for idxs in duplicate_sets:
        latest_idx = max(idxs, key=lambda i: eligible.loc[i, "_parsed_timestamp"])
        drop_idx.add(latest_idx)

    duplicate_excluded = (
        eligible.drop(index=sorted(drop_idx)).copy().reset_index(drop=True)
    )
    pilot_excluded = (
        eligible.loc[~pilot_mask].copy().reset_index(drop=True)
    )
    return (
        eligible,
        duplicate_excluded,
        pilot_excluded,
        minor_n,
        pilot_n,
        len(duplicate_sets),
        mode,
    )


def pct(n: int, denominator: int) -> str:
    return f"{n} ({100 * n / denominator:.1f}%)" if denominator else f"{n} (NA)"


def validate_categories(data: pd.DataFrame) -> None:
    c = columns(data)
    expected = {
        "health": set(HEALTH_ORDER),
        "interaction": set(INTERACTION_ORDER),
        "education": set(EDUCATION_ORDER),
        "natural_safe": set(SAFETY_ORDER),
        "consult": set(CONSULT_ORDER),
        "app": set(APP_ORDER),
        "q6": {"نعم , احيانا", "نعم , بانتظام", "نادرا", "لا , ابدا"},
        "q8": {"دائماً", "أحياناً", "نادراً", "أبداً"},
        "q9": {"الثقة بالمصدر", "الجودة", "الشهرة/التجربة", "نصيحة شخص آخر", "السعر"},
        "q21": {"نعم بالتأكيد", "ربما", "لا أعرف", "لا (لأنها طبيعية)"},
        "q26": {
            "نعم , سمعت عنه لكن لا أعرف التفاصيل",
            "نعم , أعرف ذلك جيداً",
            "لا , لم أسمع بهذا من قبل",
            "سمعت بالمصطلح بشكل عام لكن لا أعرف أمثلة",
        },
    }
    for key, allowed in expected.items():
        observed = {clean_text(v) for v in data[c[key]].tolist()}
        unexpected = observed - allowed
        if unexpected:
            raise ValueError(
                f"Unexpected response category/categories in {key}: {sorted(unexpected)}"
            )
        if "" in observed:
            raise ValueError(f"Missing response(s) in required analysis variable: {key}")

    q7_allowed = {"الأعشاب الطبية", "الأدوية من الصيدلية", "زيارة الطبيب"}
    for row_number, value in enumerate(data[c["q7"]].tolist(), start=1):
        tokens = split_multiple_response(value)
        if not tokens:
            raise ValueError(f"Blank Q7 response at analytic row {row_number}.")
        unexpected = tokens - q7_allowed
        if unexpected:
            raise ValueError(
                f"Unexpected Q7 option(s) at analytic row {row_number}: {sorted(unexpected)}"
            )


def mc_patefield(
    table: pd.DataFrame,
    replicates: int | None = None,
    seed: int | None = None,
) -> float:
    """Conditional Pearson chi-square Monte-Carlo p-value using Patefield tables."""
    # Resolve defaults at call time so CLI overrides are actually honored.
    if replicates is None:
        replicates = REPLICATES
    if seed is None:
        seed = SEED
    if replicates <= 0:
        raise ValueError("Monte-Carlo replicates must be a positive integer.")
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
    # Preserve the empirical-tail calculation used for the manuscript's reported values.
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
    c = columns(data)
    n = len(data)
    aware = int(data[c["interaction"]].map(clean_text).eq("نعم").sum())
    safe = int(
        data[c["natural_safe"]].map(clean_text).isin(["أوافق", "أوافق بشدة"]).sum()
    )
    app_definite = int(data[c["app"]].map(clean_text).eq("نعم بالتأكيد").sum())
    consult_counts = data[c["consult"]].map(clean_text).value_counts()
    consult = {cat: int(consult_counts.get(cat, 0)) for cat in CONSULT_ORDER}

    # Q6 asks about prior use of medicinal herbs to treat a health condition;
    # it is not a generic measure of all lifetime exposure to plants.
    q6_ever = int(data[c["q6"]].map(clean_text).ne("لا , ابدا").sum())

    # Q7 is a multiple-response item. Count each option at respondent level.
    q7_responses = data[c["q7"]].map(split_multiple_response)
    q7_counts = {
        option: int(q7_responses.map(lambda choices, opt=option: opt in choices).sum())
        for option in ["الأعشاب الطبية", "الأدوية من الصيدلية", "زيارة الطبيب"]
    }

    q8_always = int(data[c["q8"]].map(clean_text).eq("دائماً").sum())
    q9_trust = int(data[c["q9"]].map(clean_text).eq("الثقة بالمصدر").sum())
    q23 = q23_summary(data)

    return {
        "N": n,
        "interaction_awareness": (aware, 100 * aware / n),
        "natural_safe_agree": (safe, 100 * safe / n),
        "consult_frequency": consult,
        "app_definitely": (app_definite, 100 * app_definite / n),
        "q6_ever_treatment_use": (q6_ever, 100 * q6_ever / n),
        "q7_option_counts": q7_counts,
        "q8_always": (q8_always, 100 * q8_always / n),
        "q9_trust": (q9_trust, 100 * q9_trust / n),
        "q23": q23,
    }


def association_results(data: pd.DataFrame) -> list[dict[str, Any]]:
    c = columns(data)
    specs = [
        ("Healthcare background × interaction awareness",
         c["health"], c["interaction"], HEALTH_ORDER, INTERACTION_ORDER, "2x2"),
        # Preserve the original crosstab's sorted category order for RxC tables;
        # this also preserves the seeded Patefield Monte-Carlo results.
        ("Educational level × natural-product safety response",
         c["education"], c["natural_safe"], None, None, "RxC"),
        ("Healthcare background × consultation frequency",
         c["health"], c["consult"], None, None, "RxC"),
        ("Healthcare background × hypothetical app willingness",
         c["health"], c["app"], None, None, "RxC"),
    ]

    results: list[dict[str, Any]] = []
    for label, row_col, col_col, rows, cols, kind in specs:
        table = make_table(data, row_col, col_col, rows, cols)
        if (table.to_numpy().sum() == 0) or (np.any(table.sum(axis=0) == 0)) or (np.any(table.sum(axis=1) == 0)):
            raise ValueError(f"Empty row/column in contingency table: {label}")

        if kind == "2x2":
            a, b = int(table.iloc[0, 0]), int(table.iloc[0, 1])
            cc, d = int(table.iloc[1, 0]), int(table.iloc[1, 1])
            yates_chi2, yates_p, dof, expected = chi2_contingency(
                table.to_numpy(), correction=True
            )
            pearson_chi2 = chi2_contingency(table.to_numpy(), correction=False)[0]
            odds_ratio, fisher_p = fisher_exact([[a, b], [cc, d]], alternative="two-sided")
            if min(a, b, cc, d) == 0:
                ci = (float("nan"), float("nan"))
            else:
                se_log_or = np.sqrt(1 / a + 1 / b + 1 / cc + 1 / d)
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
            chi2, asymptotic_p, dof, expected = chi2_contingency(
                table.to_numpy(), correction=False
            )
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


def split_multiple_response(value: Any) -> set[str]:
    """Split the Google Forms comma-delimited multiple-response field."""
    return {part.strip() for part in clean_text(value).split(",") if part.strip()}


Q23_FIXED_SYMPTOMS = [
    "تقلصات أو آلام في البطن",
    "إسهال",
    "غثيان أو قيء",
    "دوخة",
    "تسارع ضربات القلب",
    "حساسية",
]
Q23_NO_SYMPTOMS = {"لم أشعر بأي أعراض", "لم اشعر بأي اعراض"}
Q23_NOT_USED = "لم استخدم"


def q23_summary(data: pd.DataFrame) -> dict[str, Any]:
    """Count Q23 predefined symptoms directly, retaining overlapping selections."""
    c = columns(data)
    raw = data[c["q23"]].map(clean_text)
    if raw.eq("").any():
        raise ValueError("Q23 contains blank responses; inspect the item denominator.")

    responses = raw.map(split_multiple_response)
    fixed_sets = responses.map(lambda choices: choices.intersection(Q23_FIXED_SYMPTOMS))
    fixed_any = fixed_sets.map(bool)
    no_symptoms = responses.map(lambda choices: bool(choices.intersection(Q23_NO_SYMPTOMS)))
    not_used = responses.map(lambda choices: Q23_NOT_USED in choices)

    # These mutually exclusive descriptive groups are constructed from the
    # recorded multi-select responses; no count is derived by subtraction.
    no_symptoms_only = no_symptoms & ~fixed_any
    other_only = (~fixed_any) & (~no_symptoms) & (~not_used) & responses.map(bool)
    not_used_only = (~fixed_any) & (~no_symptoms) & not_used
    classified = fixed_any | no_symptoms_only | other_only | not_used_only
    unclassified = ~classified

    overlap = fixed_any & no_symptoms
    symptom_option_counts = {
        symptom: int(fixed_sets.map(lambda choices, opt=symptom: opt in choices).sum())
        for symptom in Q23_FIXED_SYMPTOMS
    }
    other_only_labels = sorted({
        ", ".join(sorted(responses.iloc[i]))
        for i, flag in enumerate(other_only.tolist()) if flag
    })

    result = {
        "N": len(data),
        "predefined_symptom_any_n": int(fixed_any.sum()),
        "predefined_symptom_any_pct": 100 * float(fixed_any.sum()) / len(data),
        "no_symptoms_selected_n": int(no_symptoms.sum()),
        "no_symptoms_only_n": int(no_symptoms_only.sum()),
        "predefined_symptom_no_symptom_overlap_n": int(overlap.sum()),
        "write_in_only_n": int(other_only.sum()),
        "write_in_only_labels": other_only_labels,
        "non_use_only_n": int(not_used_only.sum()),
        "unclassified_n": int(unclassified.sum()),
        "symptom_option_counts": symptom_option_counts,
    }

    if result["unclassified_n"]:
        examples = raw[unclassified].head(10).tolist()
        raise ValueError(
            "Q23 contains response pattern(s) not covered by the explicit categories; "
            f"unclassified n={result['unclassified_n']}; examples={examples}"
        )
    if (
        result["predefined_symptom_any_n"]
        + result["no_symptoms_only_n"]
        + result["write_in_only_n"]
        + result["non_use_only_n"]
        != len(data)
    ):
        raise ValueError("Q23 mutually exclusive respondent groups do not sum to N.")
    return result


def q28_summary(data: pd.DataFrame) -> dict[str, Any]:
    """Apply respondent-level OR recoding for the four Q28 factors."""
    c = columns(data)
    responses = data[c["q28"]].map(split_multiple_response)
    if responses.map(len).eq(0).any():
        bad_rows = [int(i) + 1 for i, empty in enumerate(responses.map(len).eq(0)) if empty]
        raise ValueError(
            "Q28 contains blank responses; denominator must be reviewed. "
            f"Analytic row(s): {bad_rows[:10]}"
        )

    allowed_options = set(Q28_OPTIONS) | {Q28_ALL}
    unexpected_by_row = {
        int(i) + 1: sorted(set(answer) - allowed_options)
        for i, answer in enumerate(responses)
        if set(answer) - allowed_options
    }
    if unexpected_by_row:
        preview = dict(list(unexpected_by_row.items())[:10])
        raise ValueError(
            "Unexpected Q28 response option(s); no unrecognized category is silently ignored. "
            f"Analytic row(s) and option(s): {preview}"
        )

    all_count = int(responses.map(lambda s: Q28_ALL in s).sum())
    # "Direct" means the respondent selected the individual factor without
    # also selecting the overlapping "All of the above" option. This matches
    # the manuscript's pre-recoding direct-option counts.
    direct_counts = {
        option: int(responses.map(
            lambda s, opt=option: (opt in s) and (Q28_ALL not in s)
        ).sum())
        for option in Q28_OPTIONS
    }
    endorsed_counts = {
        option: int(responses.map(
            lambda s, opt=option: (opt in s) or (Q28_ALL in s)
        ).sum())
        for option in Q28_OPTIONS
    }
    return {
        "N": len(data),
        "all_above": all_count,
        "direct": direct_counts,
        "endorsed": endorsed_counts,
    }


def q17_q18_summary(data: pd.DataFrame) -> dict[str, Any]:
    """Keep Q17 as the primary use indicator; describe Q18 only among Q17-Yes."""
    c = columns(data)
    q17 = data[c["q17"]].map(clean_text)
    q18 = data[c["q18"]].map(clean_text)
    yes_label = "نعم (انتقل إلى السؤال 18)"
    no_label = "لا"
    unexpected = set(q17) - {yes_label, no_label}
    if unexpected:
        raise ValueError(f"Unexpected Q17 response(s): {sorted(unexpected)}")

    yes_mask = q17.eq(yes_label)
    no_mask = q17.eq(no_label)
    answered_yes = yes_mask & q18.ne("")
    missing_yes = yes_mask & q18.eq("")
    answered_no = no_mask & q18.ne("")

    tokens = [split_multiple_response(v) for v in q18[answered_yes]]
    counts: dict[str, int] = {}
    for label in ["الشاي الأخضر", "السنامكي", "العشرق"]:
        counts[label] = sum(label in response for response in tokens)

    return {
        "q17_yes": int(yes_mask.sum()),
        "q17_no": int(no_mask.sum()),
        "q18_yes_answered": int(answered_yes.sum()),
        "q18_yes_missing": int(missing_yes.sum()),
        "q18_answered_after_q17_no": int(answered_no.sum()),
        "q18_counts_among_yes_responders": counts,
        "q18_sennae_both": sum(
            ("السنامكي" in response) and ("العشرق" in response)
            for response in tokens
        ),
        "q18_denominator_answered": int(answered_yes.sum()),
        "q18_denominator_all_q17_yes": int(yes_mask.sum()),
    }


def format_associations(results: list[dict[str, Any]], label: str) -> list[str]:
    lines = [f"### {label}"]
    for r in results:
        line = (
            f"- {r['association']}: {r['test']}; "
            f"chi-square={r['chi2']:.2f}, df={r['df']}, "
            f"asymptotic p={r['asymptotic_p']:.3f}"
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
                    f"({r['expected_below_5']}/{r['expected_total']} "
                    f"expected cells <5)"
                )
            else:
                line += "; no expected cells <5"
        lines.append(line)
        lines.append("  Contingency table:")
        lines.extend("  " + line for line in r["table"].to_string().splitlines())
    return lines


def format_report(
    raw: pd.DataFrame,
    primary: pd.DataFrame,
    duplicate_excluded: pd.DataFrame,
    pilot_excluded: pd.DataFrame,
    minor_n: int,
    pilot_n: int,
    duplicate_groups: int,
    mode: str,
) -> str:
    validate_categories(primary)
    c = columns(primary)
    samples = [
        ("Primary", primary),
        ("Exact-match record excluded", duplicate_excluded),
        ("Pilot-excluded", pilot_excluded),
    ]
    desc = [(label, outcome_counts(data)) for label, data in samples]

    lines = [
        "# Analysis verification report",
        "",
        f"Input mode: {mode}",
        f"Input records: {len(raw)}",
        f"Under-18 records identified in input: {minor_n}",
        f"Primary analytic sample: {len(primary)}",
        f"Pilot records excluded in sensitivity analysis: {pilot_n}",
        f"Exact matching-response groups identified: {duplicate_groups}",
        f"Records excluded in exact-match sensitivity analysis: {len(primary) - len(duplicate_excluded)}",
        f"Runtime: Python {platform.python_version()}, pandas {pd.__version__}, "
        f"NumPy {np.__version__}, SciPy {scipy.__version__}.",
        f"Patefield Monte Carlo replicates={REPLICATES}; seed={SEED}.",
        "",
        "## Descriptive sensitivity outcomes",
        "",
        "| Outcome | Primary | Exact-match record excluded | Pilot-excluded |",
        "|---|---:|---:|---:|",
    ]

    scalar_rows = [
        ("Awareness of potential herb–drug interactions", "interaction_awareness"),
        ("Agree/strongly agree that natural products are completely safe", "natural_safe_agree"),
        ("Ever used medicinal herbs to treat a health condition (Q6)", "q6_ever_treatment_use"),
        ("Always seek/read/ask about herbs before use (Q8)", "q8_always"),
        ("Trust in source as the most important selection factor (Q9)", "q9_trust"),
        ("Definitely willing to use hypothetical Arabic-language app (Q29)", "app_definitely"),
    ]
    for label, key in scalar_rows:
        vals = [pct(res[key][0], res["N"]) for _, res in desc]
        lines.append(f"| {label} | {vals[0]} | {vals[1]} | {vals[2]} |")

    for cat, label in zip(CONSULT_ORDER, ["Always", "Often", "Sometimes", "Rarely", "Never"]):
        vals = [pct(res["consult_frequency"][cat], res["N"]) for _, res in desc]
        lines.append(f"| Q22 without professional consultation: {label} | " + " | ".join(vals) + " |")

    for label, data in samples:
        lines.extend(["", *format_associations(
            association_results(data), f"Association tests: {label} (N={len(data)})"
        )])

    primary_outcomes = outcome_counts(primary)
    n = len(primary)
    q22 = primary_outcomes["consult_frequency"]
    q22_at_least_sometimes = q22["دائماً"] + q22["غالباً"] + q22["أحياناً"]
    q22_often_always = q22["دائماً"] + q22["غالباً"]
    q23 = primary_outcomes["q23"]
    q7 = primary_outcomes["q7_option_counts"]

    lines.extend([
        "",
        "## Selected descriptive indicators reported in the main text",
        "",
        "| Indicator | Numerator / denominator | Percentage |",
        "|---|---:|---:|",
        f"| Ever used medicinal herbs to treat a health condition (Q6) | {primary_outcomes['q6_ever_treatment_use'][0]}/{n} | {primary_outcomes['q6_ever_treatment_use'][1]:.1f}% |",
        f"| Selected 'visit a physician' in the multiple-response Q7 item | {q7['زيارة الطبيب']}/{n} | {100*q7['زيارة الطبيب']/n:.1f}% |",
        f"| Always seek/read/ask about herbs before use (Q8) | {primary_outcomes['q8_always'][0]}/{n} | {primary_outcomes['q8_always'][1]:.1f}% |",
        f"| Trust in source as the most important selection factor (Q9) | {primary_outcomes['q9_trust'][0]}/{n} | {primary_outcomes['q9_trust'][1]:.1f}% |",
        f"| Definitely willing to use the hypothetical free Arabic-language app (Q29) | {primary_outcomes['app_definitely'][0]}/{n} | {primary_outcomes['app_definitely'][1]:.1f}% |",
        f"| Selected at least one of the six predefined Q23 symptom options | {q23['predefined_symptom_any_n']}/{n} | {q23['predefined_symptom_any_pct']:.1f}% |",
        f"| Q22: at least sometimes use without professional consultation (Always/Often/Sometimes) | {q22_at_least_sometimes}/{n} | {100*q22_at_least_sometimes/n:.1f}% |",
        f"| Q22: often or always use without professional consultation | {q22_often_always}/{n} | {100*q22_often_always/n:.1f}% |",
        "",
        "Q7 is a multiple-response item; the physician figure is the number who selected 'زيارة الطبيب' among their responses, not an exclusive or necessarily first-choice category.",
        "",
        "### Q23. Self-reported symptoms: direct option-level counts",
        "",
        "| Predefined symptom option | n | % of N |",
        "|---|---:|---:|",
    ])
    for symptom in Q23_FIXED_SYMPTOMS:
        count = q23["symptom_option_counts"][symptom]
        lines.append(f"| {symptom} | {count} | {100*count/n:.1f}% |")

    lines.extend([
        "",
        f"Participants selecting at least one predefined symptom: {q23['predefined_symptom_any_n']} ({q23['predefined_symptom_any_pct']:.1f}%).",
        f"Participants selecting 'no symptoms experienced': {q23['no_symptoms_selected_n']} ({100*q23['no_symptoms_selected_n']/n:.1f}%), including {q23['predefined_symptom_no_symptom_overlap_n']} who also selected at least one predefined symptom.",
        f"No-symptoms-only responses: {q23['no_symptoms_only_n']}; write-in-only responses: {q23['write_in_only_n']} ({'; '.join(q23['write_in_only_labels'])}); non-use: {q23['non_use_only_n']}.",
        "The 83-person predefined-symptom indicator is calculated directly from the six specific options. It is not obtained by subtracting the no-symptoms count from N. Multiple selections and the three overlaps are retained as recorded.",
        "",
        "## Figure 2 subgroup indicator definitions",
        "",
        "| Indicator | Healthcare background | No healthcare background |",
        "|---|---:|---:|",
    ])
    figure3_specs = [
        ("Q12: Yes (herb–drug interaction awareness)", c["health"], c["interaction"], lambda s: s.eq("نعم")),
        ("Q21: Yes definitely/Maybe (perceived toxicity risk)", c["health"], c["q21"], lambda s: s.isin(["نعم بالتأكيد", "ربما"])),
        ("Q13: Disagree/Strongly disagree (rejects absolute safety)", c["health"], c["natural_safe"], lambda s: s.isin(["لا أوافق", "لا أوافق بشدة"])),
        ("Q26: Any prior awareness of dependence potential", c["health"], c["q26"], lambda s: ~s.eq("لا , لم أسمع بهذا من قبل")),
        ("Q29: Definitely yes (app willingness)", c["health"], c["app"], lambda s: s.eq("نعم بالتأكيد")),
    ]
    h_total = int(primary[c["health"]].map(clean_text).eq("نعم").sum())
    nh_total = int(primary[c["health"]].map(clean_text).eq("لا").sum())
    for label, group_col, outcome_col, positive_fn in figure3_specs:
        g = primary[group_col].map(clean_text)
        out = primary[outcome_col].map(clean_text)
        h_n = int(positive_fn(out[g.eq("نعم")]).sum())
        nh_n = int(positive_fn(out[g.eq("لا")]).sum())
        lines.append(f"| {label} | {pct(h_n, h_total)} | {pct(nh_n, nh_total)} |")

    q28 = q28_summary(primary)
    lines.extend([
        "",
        "## Q28. Perceived contributors to potentially harmful herbal content",
        "",
        "The four factor counts below use respondent-level OR recoding: a respondent "
        "who selected 'كل ما سبق' is counted as endorsing each of the four factors. "
        "Each respondent contributes at most once to each factor. The original "
        "'كل ما سبق' selection is also reported separately. The resulting factors "
        "are non-mutually exclusive perceptions, not established causes.",
        "",
        "| Perceived factor | Direct selections excluding 'All of the above' | Endorsed after recoding n (%) |",
        "|---|---:|---:|",
    ])
    for option, english in Q28_OPTIONS.items():
        lines.append(
            f"| {english} | {q28['direct'][option]} | "
            f"{pct(q28['endorsed'][option], q28['N'])} |"
        )
    lines.append(
        f"| Selected 'All of the above' (original option) | {q28['all_above']} | Not redistributed as an additional row |"
    )

    q1718 = q17_q18_summary(primary)
    lines.extend([
        "",
        "## Q17–Q18. Weight-management herbal use (conditional item check)",
        "",
        f"- Q17 Yes: {q1718['q17_yes']}; Q17 No: {q1718['q17_no']}.",
        f"- Among Q17-Yes respondents, Q18 answered: {q1718['q18_yes_answered']}; Q18 blank: {q1718['q18_yes_missing']}.",
        f"- Q18 was also answered by {q1718['q18_answered_after_q17_no']} respondents who answered No to Q17. These responses are not used to reclassify Q17.",
        f"- Two denominators are shown to avoid ambiguity: all Q17-Yes respondents (n={q1718['q18_denominator_all_q17_yes']}) and Q17-Yes respondents who provided a nonblank Q18 answer (n={q1718['q18_denominator_answered']}).",
        "- Q18 allowed multiple selections; therefore, herb-specific counts and percentages are non-mutually exclusive and may sum to more than 100%.",
        "",
        f"| Q18 response | n | % of all Q17-Yes (n={q1718['q18_denominator_all_q17_yes']}) | % of Q17-Yes who answered Q18 (n={q1718['q18_denominator_answered']}) |",
        "|---|---:|---:|---:|",
    ])
    for label, count in q1718["q18_counts_among_yes_responders"].items():
        lines.append(
            f"| {label} | {count} | "
            f"{100 * count / q1718['q18_denominator_all_q17_yes']:.1f}% | "
            f"{100 * count / q1718['q18_denominator_answered']:.1f}% |"
        )
    lines.extend([
        "",
        f"Both السنامكي and العشرق were selected by {q1718['q18_sennae_both']} respondents; the two options are retained separately and are not merged.",
        "For interpretation in the manuscript, السنامكي refers to senna leaves and العشرق to senna fruits (pods).",
    ])

    q30_nonblank = int(primary[c["q30"]].map(clean_text).ne("").sum())
    lines.extend([
        "",
        "## Q30. Optional open-ended responses",
        "",
        f"- Nonblank entries: {q30_nonblank}/{len(primary)}.",
        f"- Blank entries: {len(primary) - q30_nonblank}/{len(primary)}.",
        "- No automated thematic coding, theme frequencies, or qualitative claims are generated by this script.",
        "",
        "## Reproducibility notes",
        "",
        "The Patefield Monte-Carlo p-values condition on both observed row and column margins. The fixed seed is reset for each sparse-table test.",
        "The exact-match sensitivity analysis excludes the latest-timestamp record from each group whose answers are identical across all answer fields (timestamp excluded), retaining the earliest-timestamp record. This is a record-level exact-match rule and does not establish that matching records came from the same respondent.",
        "The pilot-excluded sample removes eligible records dated on or before 2026-04-14. The input dataset is never modified.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    global REPLICATES, SEED
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="Survey CSV/XLSX file")
    parser.add_argument("--output", type=Path, default=Path("analysis_verification.md"))
    parser.add_argument("--replicates", type=int, default=REPLICATES)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    if args.replicates <= 0:
        parser.error("--replicates must be positive")
    REPLICATES = args.replicates
    SEED = args.seed

    raw = load_data(args.data)
    primary, duplicate_excluded, pilot_excluded, minor_n, pilot_n, duplicate_groups, mode = prepare_samples(raw)

    # Dataset-specific guardrails for the supplied cleaned analytic file.
    if mode == "clean":
        if len(primary) != 287:
            raise ValueError(f"Expected cleaned analytic N=287; found N={len(primary)}.")
        if pilot_n != 29:
            raise ValueError(f"Expected 29 pilot records dated 13–14 April; found {pilot_n}.")
        if duplicate_groups != 1 or len(duplicate_excluded) != 286:
            raise ValueError(
                "Duplicate sensitivity check differs from the verified dataset: "
                f"{duplicate_groups} exact matching-response group(s), N={len(duplicate_excluded)}."
            )
        if len(pilot_excluded) != 258:
            raise ValueError(f"Expected pilot-excluded N=258; found N={len(pilot_excluded)}.")

    # Confirm dataset-specific Q17/Q18 counts against the verified analytic dataset.
    if len(primary) == 287:
        q1718_check = q17_q18_summary(primary)
        expected_q1718 = {
            "q17_yes": 97,
            "q17_no": 190,
            "q18_yes_answered": 95,
            "q18_yes_missing": 2,
            "q18_answered_after_q17_no": 76,
            "q18_counts_among_yes_responders": {
                "الشاي الأخضر": 88,
                "السنامكي": 17,
                "العشرق": 11,
            },
            "q18_sennae_both": 4,
        }
        observed_q1718 = {key: q1718_check[key] for key in expected_q1718}
        if observed_q1718 != expected_q1718:
            raise ValueError(
                "Q17/Q18 counts differ from the verified analytic dataset: "
                f"expected {expected_q1718}; observed {observed_q1718}."
            )

    # Confirm the Q23 accounting against the verified analytic dataset.
    if len(primary) == 287:
        q23_check = q23_summary(primary)
        expected_q23 = {
            "predefined_symptom_any_n": 83,
            "no_symptoms_selected_n": 204,
            "predefined_symptom_no_symptom_overlap_n": 3,
            "write_in_only_n": 2,
            "non_use_only_n": 1,
        }
        observed_q23 = {key: q23_check[key] for key in expected_q23}
        if observed_q23 != expected_q23:
            raise ValueError(
                "Q23 counts differ from the verified analytic dataset: "
                f"expected {expected_q23}; observed {observed_q23}."
            )

    report = format_report(
        raw, primary, duplicate_excluded, pilot_excluded,
        minor_n, pilot_n, duplicate_groups, mode
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report, encoding="utf-8")
    print(report)
    print(f"\nSaved report to: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
