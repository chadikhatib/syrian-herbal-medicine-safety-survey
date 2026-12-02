# Syrian Herbal Medicine Safety & Digital Health Survey: Reproducibility Pipeline (v4.0.0)

## Overview
This repository contains the analysis pipeline, anonymized dataset (N = 287), codebook, Statistical Analysis Plan (SAP v2.2), and supplementary appendices (S1–S8, including the bilingual questionnaire) for the study:

"Medicinal plant use, safety perceptions, and self-reported awareness of herb–drug interactions among Arabic-speaking adults recruited through Syrian online networks: an exploratory cross-sectional survey" (PLOS ONE, PONE-D-26-31071, Revision R1).

This is release v4.0.0, the authoritative version for citation and reuse. The study was exploratory and was not preregistered; the SAP is a post hoc specification archived after the analyses had been run. Earlier releases (v1.0.0, v2.0.0, v2.0.1, v2.0.2 and v2.1.0) are superseded by this release; see the Release Notes for the version history. Zenodo archive: https://doi.org/10.5281/zenodo.20777941 (Concept DOI, always resolves to the latest version).

## Repository Structure
| File / folder | Description |
|---|---|
| `Anonymized Dataset N 287.csv` | Primary analytical dataset (N = 287) |
| `stats_all.py` | Reference script for the primary values reported in the manuscript (200,000 Monte Carlo tables, seed 7) |
| `stats_sensitivity.py` | Sensitivity analyses reported in S2 Appendix |
| `reproduce_analysis.py`, `analyze_syrian_herbal_survey_FINAL.py` | Verification scripts (10,000 Monte Carlo tables, seed 20260415) |
| `stats_all_output.json` | Machine-readable output underlying the manuscript tables and figures |
| Statistical Analysis Plan (SAP v2.2, PDF) | Exploratory, post hoc specification of the analyses |
| Codebook and Data Dictionary (v2.2, PDF) | Variable mapping for Q1–Q30 and derived variables |
| `Supporting_Information.zip` | S1–S8 appendices (including the bilingual questionnaire), SAP, codebook and Release Notes |
| `Release_Notes_v4_FINAL.pdf` | Version history of this repository |
| `requirements.txt` | Pinned package versions |
| `INFORMED CONSENT FORM.pdf`, `CITATION.cff`, `LICENSE` | Consent form, citation metadata, licensing |
| `archive/` | Note on superseded files (see `archive/README.md`) |

The pilot file is available in the Zenodo record (version v4). The raw export (N = 300) is retained in Zenodo version v3 (https://doi.org/10.5281/zenodo.23867488) and is not included in v4.

## Reproducibility Guide
1. Clone or download the repository files.
2. Install the dependencies: `pip install -r requirements.txt`. The documented environment is Python 3.13.5 (pandas 2.2.3, NumPy 2.3.5, SciPy 1.17.0); the values were also reproduced on Python 3.12.
3. Primary values: `python stats_all.py "Anonymized Dataset N 287.csv" stats_all_output.json`
4. Sensitivity analyses: `python stats_sensitivity.py "Anonymized Dataset N 287.csv" stats_all_output.json sensitivity_output.json`
5. Verification scripts (optional): `python reproduce_analysis.py "Anonymized Dataset N 287.csv"` and `python analyze_syrian_herbal_survey_FINAL.py "Anonymized Dataset N 287.csv"`. Their Monte Carlo outputs may differ negligibly from the primary 200,000-table values by simulation error.

## Ethics Approval
Approved by the Biomedical Ethics Committee of the Syrian Herbs & Alternative Medicine Association (SHAMNA), Syria (Approval No. SHAMNA-26-04; 10 April 2026).

## License and Citation
Source code: MIT License. Anonymized data and documentation: CC BY 4.0. Please cite the associated article and the Zenodo archive (see `CITATION.cff`).

