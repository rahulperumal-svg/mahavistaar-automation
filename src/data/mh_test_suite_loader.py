"""MahaVistaar master-suite loader.

Loads test cases from the master Excel file and uses the
'Automation Question' column as the chatbot question.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, asdict
from typing import List

import pandas as pd


# ============================================================
# PROJECT ROOT
# ============================================================

ROOT = os.path.dirname(
    os.path.dirname(
        os.path.dirname(
            os.path.abspath(__file__)
        )
    )
)


# ============================================================
# MASTER EXCEL FILE
# ============================================================

DEFAULT_PATH = os.path.join(
    ROOT,
    "data",
    "MH_Test_Suite_WITH_QUESTIONS.xlsx"
)


# ============================================================
# TEST CASE MODEL
# ============================================================

@dataclass(frozen=True)
class TestCase:

    test_case_id: str
    module: str
    sub_module: str
    title: str
    pre_condition: str
    steps: str
    expected: str
    test_result: str
    comments: str

    # NEW COLUMN
    automation_question: str

    sheet: str
    row_number: int = 0
    block_number: int = 1
    @property
    def test_id(self):
            return self.test_case_id

    @property
    def text(self):
            return self.automation_question

    def to_dict(self):
        return asdict(self)

    # --------------------------------------------------------
    # Backward compatibility
    # --------------------------------------------------------
    # Your existing framework appears to use:
    #
    # c.test_id
    # c.text
    #
    # These properties allow the old framework to continue
    # working without breaking.
    # --------------------------------------------------------

    @property
    def test_id(self):
        return self.test_case_id

    @property
    def text(self):
        return self.automation_question


# ============================================================
# CLEAN VALUE
# ============================================================

def _clean(v) -> str:

    if v is None:
        return ""

    if isinstance(v, float) and pd.isna(v):
        return ""

    s = str(v).replace("\r", "").strip()

    if s.lower() in {
        "nan",
        "none",
        "null"
    }:
        return ""

    return s


# ============================================================
# HEADER DETECTION
# ============================================================

def _header_index(values):

    normalized = {
        _clean(v).lower()
        for v in values
    }

    return (
        "test case id" in normalized
        or "test_case_id" in normalized
    )


# ============================================================
# LOAD ALL TEST CASES
# ============================================================

def load_test_cases(
    path: str = DEFAULT_PATH
) -> List[TestCase]:

    if not os.path.exists(path):

        raise FileNotFoundError(
            f"\nExcel test suite not found:\n{path}\n\n"
            f"Make sure this file exists inside your project:\n"
            f"data\\MH_Test_Suite_WITH_QUESTIONS.xlsx"
        )

    out = []

    xls = pd.ExcelFile(path)

    for sheet in xls.sheet_names:

        df = pd.read_excel(
            path,
            sheet_name=sheet,
            header=None
        )

        # ----------------------------------------------------
        # Find header rows
        # ----------------------------------------------------

        headers = [
            i
            for i in range(len(df))
            if _header_index(
                df.iloc[i].tolist()
            )
        ]

        # ----------------------------------------------------
        # Fallback header detection
        # ----------------------------------------------------

        if not headers:

            for i in range(
                min(10, len(df))
            ):

                vals = [
                    _clean(x).lower()
                    for x in df.iloc[i].tolist()
                ]

                if (
                    "test title" in vals
                    and any(
                        x in vals
                        for x in (
                            "test steps",
                            "test steps "
                        )
                    )
                ):

                    headers = [i]
                    break

        # ----------------------------------------------------
        # Process each header block
        # ----------------------------------------------------

        for block_no, h in enumerate(
            headers,
            1
        ):

            if block_no < len(headers):

                end = headers[block_no]

            else:

                end = len(df)

            # ------------------------------------------------
            # Normalize headers
            # ------------------------------------------------

            hdr = [
                _clean(x) or f"column_{j}"
                for j, x
                in enumerate(
                    df.iloc[h].tolist()
                )
            ]

            raw = df.iloc[
                h + 1:end
            ].copy()

            raw.columns = hdr

            # ------------------------------------------------
            # Column resolver
            # ------------------------------------------------

            def col(*names):

                for wanted in names:

                    for c in raw.columns:

                        if (
                            _clean(c).lower()
                            == wanted.lower()
                        ):

                            return c

                return None

            # ------------------------------------------------
            # Required columns
            # ------------------------------------------------

            cid = col(
                "Test Case ID",
                "Test_case_id"
            )

            title = col(
                "Test Title"
            )

            if not cid or not title:

                continue

            # ------------------------------------------------
            # All columns
            # ------------------------------------------------

            cols = {

                "module": col(
                    "Module"
                ),

                "sub": col(
                    "Sub Module"
                ),

                "steps": col(
                    "Test steps",
                    "Test Steps"
                ),

                "expected": col(
                    "Expected Results",
                    "Expected Result"
                ),

                "result": col(
                    "Test result",
                    "Test Result"
                ),

                "comments": col(
                    "Comments"
                ),

                # --------------------------------------------
                # NEW COLUMN
                # --------------------------------------------

                "automation_question": col(
                    "Automation Question"
                ),
            }

            # ------------------------------------------------
            # Read rows
            # ------------------------------------------------

            for idx, r in raw.iterrows():

                tc = _clean(
                    r.get(cid)
                )

                tt = _clean(
                    r.get(title)
                )

                if (
                    not tc
                    or not tt
                    or tc.lower()
                    == "test case id"
                ):

                    continue

                # --------------------------------------------
                # Automation question
                # --------------------------------------------

                automation_question = ""

                if cols["automation_question"]:

                    automation_question = _clean(
                        r.get(
                            cols[
                                "automation_question"
                            ]
                        )
                    )

                # ------------------------------------------------
                # IMPORTANT FALLBACK
                # ------------------------------------------------
                #
                # If Automation Question is blank,
                # use Test Title rather than crashing.
                #
                # This is only a fallback.
                # Normally the NEW Excel column will be used.
                # ------------------------------------------------

                if not automation_question:

                    automation_question = tt

                # ------------------------------------------------
                # Create TestCase
                # ------------------------------------------------

                out.append(
                    TestCase(

                        test_case_id=tc,

                        module=_clean(
                            r.get(
                                cols["module"]
                            )
                        ),

                        sub_module=_clean(
                            r.get(
                                cols["sub"]
                            )
                        ),

                        title=tt,

                        pre_condition=_clean(
                            r.get(
                                col(
                                    "Pre Condition"
                                )
                            )
                        ),

                        steps=_clean(
                            r.get(
                                cols["steps"]
                            )
                        ),

                        expected=_clean(
                            r.get(
                                cols["expected"]
                            )
                        ),

                        test_result=_clean(
                            r.get(
                                cols["result"]
                            )
                        ),

                        comments=_clean(
                            r.get(
                                cols["comments"]
                            )
                        ),

                        # ----------------------------------------
                        # THIS IS THE IMPORTANT PART
                        # ----------------------------------------

                        automation_question=
                            automation_question,

                        sheet=sheet,

                        row_number=idx + 1,

                        block_number=block_no
                    )
                )

    # ========================================================
    # REMOVE EXACT DUPLICATES
    # ========================================================

    seen = set()

    unique = []

    for c in out:

        key = (
            c.sheet,
            c.test_case_id,
            c.title,
            c.row_number
        )

        if key not in seen:

            seen.add(key)

            unique.append(c)

    return unique


# ============================================================
# GET CASES FOR ONE SHEET
# ============================================================

def get_cases_for_sheet(
    sheet: str,
    path: str = DEFAULT_PATH
):

    return [
        x
        for x in load_test_cases(path)
        if x.sheet == sheet
    ]


# ============================================================
# SHEET NORMALIZATION
# ============================================================

def normalize_sheet(
    name: str
) -> str:

    return re.sub(
        r"[^a-z0-9]+",
        "_",
        name.lower()
    ).strip("_")


# ============================================================
# SLUG
# ============================================================

def slug(
    text: str
) -> str:

    return re.sub(
        r"[^a-zA-Z0-9]+",
        "_",
        text
    ).strip("_").lower()[:80] or "case"